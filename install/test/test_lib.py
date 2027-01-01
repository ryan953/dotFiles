# Run with: uv run --no-project --python 3.15 install/test/test_lib.py
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from getpass import getuser
from inspect import getsource
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "install"))

import config
from lib.cleanup import find_leftovers, removal_command
from lib.fetch import ensure_repo
from lib.files import for_platform, list_files, lock
from lib.generate import generate
from lib.link import adopt, force_link, inspect, link
from lib.shell import ask, output, run
from lib.skills import link_skills, prune_skills
from lib.task import Skip, Task, run_steps, select, step, task, unattended
from tasks import agents, cleanup, dotfiles, macos, packages, plugins, schedule


def git(cwd, *args):
    command = ["git", "-C", cwd, "-c", "user.name=t", "-c", "user.email=t@example.com", *args]
    env = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null"}
    return subprocess.run(command, check=True, capture_output=True, text=True, env=env).stdout.strip()


class TempDirTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name).resolve()


class ShellTest(unittest.TestCase):
    def test_values_are_quoted(self):
        for value in ["it's a $HOME; b", "", "a  b", "$(id)", "*", 'a"b', "a\nb"]:
            self.assertEqual(output(t"printf %s {value}"), value)

    def test_a_value_joins_the_text_around_it(self):
        self.assertEqual(output(t"echo {'/x y'}/z"), "/x y/z\n")

    def test_lists_are_separate_arguments(self):
        self.assertEqual(output(t"printf '%s,' {['a b', 'c']}"), "a b,c,")
        self.assertEqual(output(t"{[]} echo hi"), "hi\n")

    def test_shell_syntax_works(self):
        self.assertEqual(output(t"printf %s {'a b'} | tr a-z A-Z"), "A B")
        self.assertEqual(output(t"false || echo no"), "no\n")
        self.assertEqual(output(t'bash -c "$(echo echo ok)"'), "ok\n")

    def test_failures(self):
        failed = ask(t"sh -c {'echo why >&2; exit 7'}")
        self.assertEqual((failed.returncode, failed.stderr), (7, "why\n"))
        for command in [t"false", t"false | cat", t"false; true"]:
            with self.assertRaises(subprocess.CalledProcessError):
                run(command)

    def test_refuses_what_it_cannot_quote(self):
        with self.assertRaises(TypeError):
            run(f"echo {1}")
        with self.assertRaises(TypeError):
            run(t"echo {1:>5}")


class LinkTest(TempDirTest):
    def setUp(self):
        super().setUp()
        self.source = self.dir / "repo"
        self.dest = self.dir / "home/nested/file"
        self.source.write_text("repo")

    def put(self, content):
        self.dest.parent.mkdir(parents=True, exist_ok=True)
        self.dest.write_text(content)

    def test_creates_parents_and_is_a_noop_the_second_time(self):
        self.assertEqual(link(self.source, self.dest), "missing")
        self.assertEqual(self.dest.readlink(), self.source)
        self.assertEqual(link(self.source, self.dest), "linked")

    def test_replaces_an_identical_file(self):
        self.put("repo")
        self.assertEqual(link(self.source, self.dest), "same")
        self.assertEqual(inspect(self.source, self.dest), "linked")
        self.assertEqual(os.listdir(self.dest.parent), ["file"])

    def test_replaces_a_dangling_link_but_not_one_to_something_else(self):
        self.dest.parent.mkdir(parents=True)
        self.dest.symlink_to("/nowhere")
        self.assertEqual(link(self.source, self.dest), "stale")
        self.dest.unlink()
        self.dest.symlink_to("/usr")
        self.assertEqual(link(self.source, self.dest), "conflict")
        self.assertEqual(self.dest.readlink(), Path("/usr"))

    def test_leaves_the_repo_alone_when_a_parent_directory_is_the_link(self):
        (self.dir / "repodir").mkdir()
        (self.dir / "repodir/file").write_text("repo")
        (self.dir / "linked").symlink_to(self.dir / "repodir")
        self.assertEqual(link(self.dir / "repodir/file", self.dir / "linked/file"), "linked")
        self.assertEqual((self.dir / "repodir/file").read_text(), "repo")

    def test_an_edited_file_is_left_alone_until_forced_or_adopted(self):
        self.put("mine")
        self.assertEqual(link(self.source, self.dest), "conflict")
        self.assertEqual(self.dest.read_text(), "mine")

        saved = force_link(self.source, self.dest)
        self.assertEqual(saved.read_text(), "mine")
        self.assertEqual(self.dest.read_text(), "repo")

        self.dest.unlink()
        self.put("mine again")
        self.assertNotEqual(force_link(self.source, self.dest), saved)
        self.assertEqual(saved.read_text(), "mine")

        self.dest.unlink()
        self.put("adopted")
        adopt(self.source, self.dest)
        self.assertEqual(self.source.read_text(), "adopted")
        self.assertEqual(inspect(self.source, self.dest), "linked")

    def test_generate_backs_up_edits_but_not_its_own_output(self):
        written = {}
        self.source.chmod(0o755)

        def script(body):
            self.source.write_text(f"#!/bin/sh\n{body}\n")

        script("echo one")
        self.assertIsNone(generate(self.source, self.dest, written))
        script("echo two")
        self.assertIsNone(generate(self.source, self.dest, written))
        self.assertEqual(self.dest.read_text(), "two\n")

        script("echo partial; exit 1")
        with self.assertRaises(subprocess.CalledProcessError):
            generate(self.source, self.dest, written)
        self.assertEqual(self.dest.read_text(), "two\n")

        self.put("mine")
        self.dest.chmod(0o600)
        script("echo three")
        with self.assertRaises(Skip):
            generate(self.source, self.dest, written, keep_edits=True)
        self.assertEqual(self.dest.read_text(), "mine")
        self.assertEqual(generate(self.source, self.dest, written).read_text(), "mine")
        script("echo four")
        self.assertIsNone(generate(self.source, self.dest, written, keep_edits=True))
        self.assertEqual(self.dest.read_text(), "four\n")


class SkillsTest(TempDirTest):
    def setUp(self):
        super().setUp()
        self.sources = self.dir / "sources"
        self.folder = self.dir / "home/skills"
        self.aside = self.dir / "aside"
        self.wanted = {name: self.sources / name for name in ("commit", "diff")}
        for source in self.wanted.values():
            source.mkdir(parents=True)
            (source / "SKILL.md").write_text("repo")

    def link(self):
        link_skills(self.wanted, self.folder, self.aside)

    def test_moves_old_copies_aside_and_leaves_other_links(self):
        for _ in range(2):  # the second time, `aside` already has one
            shutil.rmtree(self.folder, ignore_errors=True)
            (self.folder / "commit").mkdir(parents=True)
            (self.folder / "commit/SKILL.md").write_text("old copy")
            (self.folder / "diff").symlink_to("/usr")
            self.link()
            self.link()
            self.assertEqual(sorted(os.listdir(self.folder)), ["commit", "diff"])
            self.assertEqual((self.folder / "commit/SKILL.md").read_text(), "repo")
            self.assertEqual((self.folder / "diff").readlink(), Path("/usr"))
        self.assertEqual([f.read_text() for f in self.aside.glob("*/SKILL.md")], ["old copy"] * 2)

    def test_prunes_only_its_own_links(self):
        self.link()
        (self.folder / "mine").mkdir()
        (self.folder / "other").symlink_to("/usr")
        (self.folder / "gone").symlink_to(self.sources / "gone")
        (self.folder / "dangling").symlink_to("../nowhere")
        prune_skills({"commit": self.wanted["commit"]}, self.folder, self.sources)
        self.assertEqual(sorted(os.listdir(self.folder)), ["commit", "mine", "other"])


class CleanupTest(TempDirTest):
    def test_reports_broken_links_and_leftovers_but_not_your_own_files(self):
        (self.dir / "bin").mkdir()
        (self.dir / "bin/broken").symlink_to("/nowhere")
        (self.dir / "bin/works").symlink_to("/usr")
        (self.dir / "bin/mine").write_text("a file of my own")
        (self.dir / ".volta").mkdir()
        agent = "Library/LaunchAgents/com.example.old.plist"
        (self.dir / agent).parent.mkdir(parents=True)
        (self.dir / agent).touch()

        links = ["bin/broken", "bin/works", "bin/mine", "bin/gone"]
        found = find_leftovers(self.dir, links, [".volta", ".nvm", agent])
        self.assertEqual(found, [".volta", agent, "bin/broken"])
        self.assertEqual(
            [removal_command(self.dir, path) for path in found],
            [
                "rm -rf ~/.volta",
                f"launchctl bootout gui/$UID/com.example.old; rm ~/{agent}",
                "rm ~/bin/broken",
            ],
        )

    def test_the_lists_need_no_quoting_and_name_nothing_we_install(self):
        paths = config.REMOVED_LINKS + config.REMOVED
        self.assertEqual([p for p in paths if not re.fullmatch(r"[\w./-]+", p) or p.startswith("/")], [])
        installed = list_files(ROOT / "templates") + list_files(ROOT / "generators")
        self.assertEqual([p for p in paths if any(f == p or f.startswith(f"{p}/") for f in installed)], [])


class TaskTest(unittest.TestCase):
    def test_a_failure_blocks_what_needs_it_and_nothing_else(self):
        ran = []

        def ok(name, **options):
            return task(name, **options)(lambda: ran.append(name))

        @task("bad")
        def bad():
            raise RuntimeError("no")

        @task("skipped")
        def skipped():
            raise Skip("done")

        results = run_steps([
            step("one", "", [bad, ok("child", needs=["bad"]), ok("grandchild", needs=["child"])]),
            step("two", "", [skipped, ok("after-skip", needs=["skipped"])]),
        ])
        self.assertEqual(ran, ["after-skip"])
        self.assertEqual([r.status for r in results], ["failed", "blocked", "blocked", "skipped", "ok"])

    def test_select_takes_steps_or_single_tasks_and_rejects_typos(self):
        x, y, z = (task(name)(lambda: None) for name in "xyz")
        steps = [step("a", "", [x, y]), step("b", "", [z])]
        self.assertEqual([t.name for s in select(steps, ["a:y", "b"]) for t in s.tasks], ["y", "z"])
        with self.assertRaisesRegex(ValueError, "Unknown step: a:nope"):
            select(steps, ["a:nope"])


class UpdateTest(TempDirTest):
    def test_leaves_out_attended_tasks_and_empty_steps(self):
        free, person = task("free")(print), task("person", attended="needs sudo")(print)
        steps = unattended([step("a", "", [free, person]), step("b", "", [person])])
        self.assertEqual([(s.name, [t.name for t in s.tasks]) for s in steps], [("a", ["free"])])

    def test_no_task_that_uses_sudo_runs_by_itself(self):
        modules = [agents, cleanup, dotfiles, macos, packages, plugins, schedule]
        tasks = [t for m in modules for t in vars(m).values() if isinstance(t, Task)]
        self.assertGreater(len(tasks), 20)
        by_itself = [t.name for t in tasks if not t.attended and "sudo" in getsource(t.run)]
        self.assertEqual(by_itself, [])

    def test_an_update_leaves_casks_that_are_installed_or_ask_for_a_password(self):
        casks = {"zoom": "pkg", "gcloud-cli": "installer", "boop": "app", "font": "font"}
        info = {"casks": [{"token": n, "artifacts": [{"zap": []}, {kind: []}]} for n, kind in casks.items()]}
        brew = self.dir / "brew"
        brew.write_text(
            "#!/bin/sh\ncase \"$1\" in\n"
            "bundle) printf '%s\\n' slack zoom gcloud-cli boop tap/x/font ;;\n"
            "list) echo slack ;;\n"
            f"info) echo '{json.dumps(info)}' ;;\nesac\n"
        )
        brew.chmod(0o755)
        with patch.dict(os.environ, PATH=f"{self.dir}:{os.environ['PATH']}"):
            self.assertEqual(packages.casks_to_leave(), ["slack", "zoom", "gcloud-cli"])

    def test_only_one_run_at_a_time(self):
        file = self.dir / "state/lock"
        with lock(file, wait=False) as first, lock(file, wait=False) as second:
            self.assertEqual((first, second), (True, False))
        with lock(file, wait=False) as again:
            self.assertTrue(again)


# Stands in for TypeScript 7's server. The error it reports is its own version.
TSC = """
const { version } = require("../package.json");
const send = (message) => {
  const body = JSON.stringify({ jsonrpc: "2.0", ...message });
  process.stdout.write(`Content-Length: ${body.length}\\r\\n\\r\\n${body}`);
};
let text = "";
process.stdin.on("data", (chunk) => {
  text += chunk;
  for (let m; (m = /Content-Length: (\\d+)\\r\\n\\r\\n/.exec(text)) && text.length >= m[0].length + +m[1]; ) {
    const { id, method } = JSON.parse(text.slice(m[0].length, m[0].length + +m[1]));
    text = text.slice(m[0].length + +m[1]);
    if (method === "initialize") send({ id, result: { capabilities: {} } });
    if (method === "textDocument/diagnostic") send({ id, result: { kind: "full", items: [{ message: version }] } });
  }
});
"""


@unittest.skipUnless(shutil.which("node"), "needs Node")
class TypescriptLanguageServerTest(TempDirTest):
    def install(self, folder, version):
        lib = self.dir / folder / "node_modules/typescript"
        (lib / "bin").mkdir(parents=True)
        (lib / "package.json").write_text(json.dumps({"version": version}))
        (lib / "bin/tsc").write_text(TSC)

    def errors(self, count, *files):
        """Opens the files, and returns the first errors that come back, by file."""
        command = [ROOT / "templates/bin/typescript-language-server", "--stdio"]
        server = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.addCleanup(server.stdout.close)
        self.addCleanup(server.wait)
        self.addCleanup(server.stdin.close)

        def send(**message):
            body = json.dumps({"jsonrpc": "2.0", **message})
            server.stdin.write(f"Content-Length: {len(body)}\r\n\r\n{body}".encode())
            server.stdin.flush()

        send(id=1, method="initialize", params={"capabilities": {}})
        for file in files:
            path = self.dir / file
            path.parent.mkdir(parents=True, exist_ok=True)
            document = {"uri": path.as_uri(), "languageId": "typescript", "version": 1, "text": ""}
            send(method="textDocument/didOpen", params={"textDocument": document})
        found = {}
        while len(found) < count:
            size = int(server.stdout.readline().split(b":")[1])
            server.stdout.readline()
            message = json.loads(server.stdout.read(size))
            if message.get("method") == "textDocument/publishDiagnostics":
                file = Path(message["params"]["uri"].removeprefix("file://")).relative_to(self.dir)
                found[str(file)] = message["params"]["diagnostics"][0]["message"]
        return found

    def test_each_file_gets_the_version_of_its_own_project(self):
        self.install("one", "7.2.0")
        self.install("two", "7.3.0")
        files = ["one/packages/ui/a.ts", "two/a.ts"]
        self.assertEqual(self.errors(2, *files), dict(zip(files, ["7.2.0", "7.3.0"])))

    def test_a_project_without_a_server_gets_no_errors(self):
        self.install("old", "5.9.0")
        self.install("one", "7.2.0")
        self.assertEqual(self.errors(1, "none/a.ts", "old/a.ts", "one/a.ts"), {"one/a.ts": "7.2.0"})


class ConfigTest(unittest.TestCase):
    def test_for_platform_drops_only_the_other_os(self):
        only = {"darwin": ["Library/", "bin/gs"], "linux": ["bin/inotify"]}
        files = [".zshrc", "Library/a", "bin/gs", "bin/gs2", "bin/inotify"]
        self.assertEqual(for_platform(files, only, "linux"), [".zshrc", "bin/gs2", "bin/inotify"])
        self.assertEqual(for_platform(files, only, "darwin"), [".zshrc", "Library/a", "bin/gs", "bin/gs2"])

    def test_renovate_can_see_every_pin(self):
        managers = json.loads((ROOT / "renovate.json").read_text())["customManagers"]
        code = re.sub(r"^#.*$", "", (ROOT / "install/config.py").read_text(), flags=re.MULTILINE)

        def count(text, patterns):
            # JavaScript and Python spell named groups differently
            return sum(len(re.findall(p.replace("(?<", "(?P<"), text)) for p in patterns)

        patterns = [p for m in managers if "config" in m["managerFilePatterns"][0] for p in m["matchStrings"]]
        self.assertEqual(count(code, patterns), count(code, [r"\b(?:github|git)\("]))
        self.assertEqual(count((ROOT / "install.sh").read_text(), managers[-1]["matchStrings"]), 1)


class ClaudeSettingsTest(unittest.TestCase):
    def build(self, profile):
        command = [sys.executable, ROOT / "claude/build-settings.py", "--profile", profile]
        return json.loads(subprocess.run(command, check=True, capture_output=True, text=True).stdout)

    def test_every_profile_keeps_the_permissions_and_auto_mode_defaults(self):
        base = json.loads((ROOT / "claude/settings/base.json").read_text())
        for profile in ("work", "personal", "srv", "srv-claude"):
            settings = self.build(profile)
            # A layer can add rules, but the shared ones always apply
            for rules in ("allow", "deny"):
                self.assertLessEqual(set(base["permissions"][rules]), set(settings["permissions"][rules]))
            self.assertEqual(settings["permissions"]["defaultMode"], base["permissions"]["defaultMode"])
            for name, rules in settings["autoMode"].items():
                if isinstance(rules, list):
                    self.assertEqual(rules[0], "$defaults", f"{profile} {name}")

    def test_the_container_names_its_own_profile(self):
        with tempfile.TemporaryDirectory() as config_home:
            env = {**os.environ, "DOTFILES_PROFILE": "srv-claude", "XDG_CONFIG_HOME": config_home}
            command = [ROOT / "templates/bin/dotfiles-profile", "--init"]
            result = subprocess.run(command, check=True, capture_output=True, text=True, env=env)
            self.assertEqual(result.stdout, "srv-claude\n")
            self.assertEqual(os.listdir(config_home), [])

    def test_work_and_mac_settings_stay_on_their_hosts(self):
        self.assertIn("box@box", self.build("work")["enabledPlugins"])
        self.assertNotIn("box@box", self.build("personal")["enabledPlugins"])
        self.assertNotIn("~", self.build("work")["extraKnownMarketplaces"]["box"]["source"]["path"])
        self.assertIn("Notification", self.build("work")["hooks"])
        self.assertNotIn("Notification", self.build("srv")["hooks"])


class ClaudeAppSettingsTest(TempDirTest):
    """Compares the desktop app's settings on this laptop with the reference in the repo."""

    REFERENCE = {
        "preferences": {
            "folders": ["$HOME/code", "$HOME/gone"],
            "fallback": {"$ACCOUNT": True},
            "epitaxyPrefs": {"mode": "draft"},
            "missing": 1,
        },
        "presets": {"code": {"target": {"cwd": "$HOME"}, "settings": {"effort": "high"}}},
    }

    def drift(self, folders, mode, presets):
        home, repo = self.dir / "home", self.dir / "claude"
        app = home / "Library/Application Support/Claude"
        app.mkdir(parents=True)
        repo.mkdir()
        preferences = {
            "folders": [f"{home}/{folder}" for folder in folders],
            "fallback": {"account-1": True, "account-2": False},
            "epitaxyPrefs": {"mode": mode},
            "private": "not in the reference",
        }
        for name, data in {
            "config.json": {"lastKnownAccountUuid": "account-1", "oauth": "token-1"},
            "claude_desktop_config.json": {"preferences": preferences},
            "ccd-session-presets.json": {"byAccount": {"account-1": {"presets": presets(str(home))}}},
        }.items():
            (app / name).write_text(json.dumps(data))
        # The script reads the reference next to itself, so it runs from a copy
        shutil.copy(ROOT / "claude/app-settings.py", repo)
        (repo / "app-settings.json").write_text(json.dumps(self.REFERENCE))
        command = [sys.executable, repo / "app-settings.py"]
        result = subprocess.run(command, capture_output=True, text=True, env={**os.environ, "HOME": str(home)})
        self.assertEqual(result.stderr, "")
        return result.returncode, [line for line in result.stdout.splitlines() if line[:2] in ("+ ", "- ", "~ ")]

    def test_lists_only_what_differs_from_the_reference(self):
        def presets(home):
            return [
                {"id": "1", "name": "code", "target": {"cwd": home}, "settings": {"effort": "low"}},
                {"id": "2", "name": "new", "target": {"cwd": home}},
            ]

        code, lines = self.drift(["code", "extra"], "create", presets)
        self.assertEqual(code, 1)
        self.assertEqual(
            lines,
            [
                '+ preferences.folders[] "$HOME/extra"',
                '- preferences.folders[] "$HOME/gone"',
                '~ preferences.epitaxyPrefs.mode: "draft" -> "create"',
                "- preferences.missing = 1",
                '~ presets.code.settings.effort: "high" -> "low"',
                "+ presets.new",
            ],
        )

    def test_the_reference_in_the_repo_has_no_home_path(self):
        text = (ROOT / "claude/app-settings.json").read_text()
        self.assertNotRegex(text, "/Users/|/home/")
        self.assertEqual(set(json.loads(text)), {"preferences", "presets", "code_tab"})


class LintHookTest(TempDirTest):
    """The hook that lints what Claude edits. Claude sees stderr, and only on exit 2."""

    def lint(self, manager, exit_code, scripts, installed=True):
        package = {"packageManager": f"{manager}@1.0.0", "scripts": scripts, "devDependencies": {"eslint": "1"}}
        (self.dir / "package.json").write_text(json.dumps(package))
        (self.dir / "a.js").write_text("a")
        if installed:
            (self.dir / "node_modules").mkdir()
        stub = self.dir / "bin" / manager
        stub.parent.mkdir()
        stub.write_text(f"#!/bin/sh\necho \"ran: $*\"\nexit {exit_code}\n")
        stub.chmod(0o755)
        env = {**os.environ, "PATH": f"{stub.parent}:/usr/bin:/bin"}
        event = json.dumps({"tool_input": {"file_path": str(self.dir / "a.js")}})
        hook = ROOT / "templates/.claude/lint.sh"
        return subprocess.run([hook], input=event, capture_output=True, text=True, env=env)

    def test_errors_that_are_left_reach_claude(self):
        result = self.lint("pnpm", 1, {"lint": "eslint"})
        self.assertEqual(result.returncode, 2)
        self.assertIn("ran: run lint --fix a.js", result.stderr)

    def test_npm_needs_a_separator_before_the_flags(self):
        self.assertIn("ran: run lint -- --fix a.js", self.lint("npm", 1, {"lint": "eslint"}).stderr)

    def test_yarn_runs_a_linter_without_a_script(self):
        self.assertIn("ran: run eslint --fix a.js", self.lint("yarn", 1, {}).stderr)

    def test_quiet_when_nothing_is_left_to_fix(self):
        result = self.lint("pnpm", 0, {"lint": "eslint"})
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def test_quiet_before_the_packages_are_installed(self):
        self.assertEqual(self.lint("pnpm", 1, {"lint": "eslint"}, installed=False).returncode, 0)


class HomePathHookTest(TempDirTest):
    """The hook that spots full home paths in what Claude writes. Claude sees stderr, and only on exit 2."""

    def edit(self, file, response=None, **tool_input):
        hook = ROOT / "templates/.claude/warn-home-path.sh"
        event = {"tool_input": {"file_path": str(self.dir / file), **tool_input}, "tool_response": response or {}}
        env = {**os.environ, "HOME": "/Users/jo.b"}
        result = subprocess.run([hook], input=json.dumps(event), capture_output=True, text=True, env=env)
        self.assertIn((result.returncode, bool(result.stderr)), [(0, False), (2, True)])
        return result.stderr

    def test_reports_a_new_home_path(self):
        git(self.dir, "init", "-q")
        self.assertIn("adds /Users/jo.b,", self.edit("a.sh", content="cd /Users/jo.b/code"))
        self.assertIn("adds /home/jo.b,", self.edit("a.sh", old_string="x", new_string='"/home/jo.b"'))
        user = getuser()
        self.assertIn(f"adds /home/{user},", self.edit("a.sh", content=f"cd /home/{user}/code"))
        self.assertIn("adds", self.edit("a.sh", {"originalFile": "x"}, content="/Users/jo.b"))

    def test_ignores_the_rest(self):
        self.assertEqual(self.edit("a.sh", content="/Users/jo.b/code"), "")  # not in a repo
        git(self.dir, "init", "-q")
        (self.dir / ".gitignore").write_text(".env\n")
        self.assertEqual(self.edit(".env", content="/Users/jo.b/code"), "")
        for text in ["$HOME/code ~/code", "/Users/jo.bell/code", "/Users/joxb/code", "/Users/other"]:
            self.assertEqual(self.edit("a.sh", content=text), "")
        was = "cd /Users/jo.b/code"
        self.assertEqual(self.edit("a.sh", old_string=was, new_string=was + " && ls"), "")
        self.assertEqual(self.edit("a.sh", {"originalFile": was}, content=was + "\n"), "")


class GitTest(TempDirTest):
    def test_ensure_repo_moves_to_the_pin_and_the_clone_can_still_be_pulled(self):
        origin, clone, fresh = self.dir / "origin", self.dir / "clone", self.dir / "fresh"

        def commit():
            git(origin, "commit", "-q", "--allow-empty", "-m", "x")
            return git(origin, "rev-parse", "HEAD")

        git(self.dir, "init", "-q", origin)
        git(origin, "config", "uploadpack.allowFilter", "true")  # as GitHub does
        first, second = commit(), commit()
        git(origin, "tag", "-a", "v1", "-m", "v1")
        third = commit()
        url = f"file://{origin}"
        git(self.dir, "clone", "-q", "--depth", "1", url, clone)  # how the old install script left it

        for ref, expected in [(first, first), ("v1", second), (third, third), ("v1", second), (first, first)]:
            ensure_repo(url, clone, ref)
            self.assertEqual(git(clone, "rev-parse", "HEAD"), expected)
        git(clone, "pull", "-q", "--ff-only")
        self.assertEqual(git(clone, "rev-parse", "HEAD"), third)

        ensure_repo(url, fresh, "v1")
        self.assertEqual(git(fresh, "rev-parse", "HEAD"), second)

    def test_dotfiles_pull_fast_forwards_and_leaves_local_work_alone(self):
        origin, clone = self.dir / "origin", self.dir / "clone"
        (origin / "templates/bin").mkdir(parents=True)
        shutil.copy(ROOT / "templates/bin/dotfiles-pull", origin / "templates/bin/dotfiles-pull")
        (origin / "install.sh").write_text('#!/bin/sh\necho "$*" >> "$HOME/runs"\necho "✘ broken"\n[ ! -e "$HOME/fail" ]\n')
        (origin / "install.sh").chmod(0o755)
        rc = clone / "rc"
        home = self.dir / "home"
        home.mkdir()
        env = {**os.environ, "HOME": str(home)}

        def updates():
            return (home / "runs").read_text().splitlines()

        def publish(content):
            (origin / "rc").write_text(content)
            git(origin, "add", "-A")
            git(origin, "commit", "-q", "-m", content)

        def pull(*tasks):
            return subprocess.run([self.dir / "pull", *tasks], check=True, capture_output=True, text=True, env=env).stdout

        git(self.dir, "init", "-q", "-b", "main", origin)
        publish("one")
        git(self.dir, "clone", "-q", origin, clone)
        (self.dir / "pull").symlink_to(clone / "templates/bin/dotfiles-pull")  # as in ~/bin

        self.assertEqual(pull(), "")
        self.assertEqual(updates(), ["--update"])  # also without new commits
        publish("two")
        self.assertRegex(pull(), r"two\n$")
        self.assertEqual(len(updates()), 2)
        self.assertEqual(rc.read_text(), "two")

        (clone / "other").write_text("unrelated work")
        publish("three")
        pull("link", "agents")
        self.assertEqual(updates()[-1], "link agents --update")
        self.assertEqual(rc.read_text(), "three")

        (home / "fail").touch()
        with self.assertRaises(subprocess.CalledProcessError) as failed:
            pull()
        self.assertIn("✘ broken", failed.exception.stdout)
        (home / "fail").unlink()
        ran = len(updates())

        rc.write_text("mine")
        publish("four")
        with self.assertRaises(subprocess.CalledProcessError):
            pull()
        self.assertEqual(rc.read_text(), "mine")
        self.assertIn("behind 1", git(clone, "status", "-sb"))

        git(clone, "checkout", "-q", "-b", "topic")
        self.assertIn("is on topic", pull())
        self.assertEqual(len(updates()), ran)  # not with local work in the way
        self.assertEqual(rc.read_text(), "mine")

    def test_dotfiles_pull_follows_the_same_rules_for_the_skills_checkout(self):
        home, dotfiles, origin = self.dir / "home", self.dir / "dotfiles", self.dir / "skills"
        skills = home / "code/skills"
        skills.parent.mkdir(parents=True)

        def publish(content, repo=origin):
            (repo / "skill").write_text(content)
            git(repo, "add", "-A")
            git(repo, "commit", "-q", "-m", content)

        def pull(ok):
            """Runs it, and returns what it printed and whether it went on to the update."""
            (home / "ran").unlink(missing_ok=True)
            env = {**os.environ, "HOME": str(home)}
            done = subprocess.run([clone / "templates/bin/dotfiles-pull"], capture_output=True, text=True, env=env)
            self.assertEqual(done.returncode == 0, ok, done.stderr)
            return done.stdout, (home / "ran").exists()

        (dotfiles / "templates/bin").mkdir(parents=True)
        shutil.copy(ROOT / "templates/bin/dotfiles-pull", dotfiles / "templates/bin/dotfiles-pull")
        (dotfiles / "install.sh").write_text('#!/bin/sh\ncp "$HOME/code/skills/skill" "$HOME/ran"\n')
        (dotfiles / "install.sh").chmod(0o755)
        for repo in (dotfiles, origin):
            git(self.dir, "init", "-q", "-b", "main", repo)
            publish("one", repo)
        clone = self.dir / "clone"
        git(self.dir, "clone", "-q", dotfiles, clone)
        git(self.dir, "clone", "-q", origin, skills)

        publish("two")
        self.assertRegex(pull(ok=True)[0], r"two\n$")
        self.assertEqual((home / "ran").read_text(), "two")  # pulled before the update

        (skills / "other").write_text("unrelated work")
        publish("three")
        pull(ok=True)
        self.assertEqual((skills / "skill").read_text(), "three")

        (skills / "skill").write_text("mine")
        publish("four")
        printed, updated = pull(ok=False)
        self.assertIn(f"Could not pull {skills}", printed)
        self.assertTrue(updated)  # dotfiles doesn't wait for it
        self.assertEqual((skills / "skill").read_text(), "mine")
        self.assertIn("behind 1", git(skills, "status", "-sb"))

        git(skills, "checkout", "-q", "-b", "topic")
        printed, updated = pull(ok=True)
        self.assertIn(f"{skills} is on topic", printed)
        self.assertTrue(updated)
        self.assertEqual((skills / "skill").read_text(), "mine")

        git(skills, "checkout", "-q", "-f", "main")
        git(clone, "checkout", "-q", "-b", "topic")
        printed, updated = pull(ok=True)
        self.assertFalse(updated)
        self.assertEqual((skills / "skill").read_text(), "four")  # nor does this wait for dotfiles

        publish("mine", skills)
        publish("five")
        pull(ok=False)
        self.assertIn("ahead 1, behind 1", git(skills, "status", "-sb"))

    def test_dotfiles_pull_checks_in_with_sentry(self):
        origin, clone, home = self.dir / "origin", self.dir / "clone", self.dir / "home"
        (origin / "templates/bin").mkdir(parents=True)
        shutil.copy(ROOT / "templates/bin/dotfiles-pull", origin / "templates/bin/dotfiles-pull")
        (origin / "install.sh").write_text('#!/bin/sh\n[ ! -e "$HOME/fail" ]\n')
        (origin / "install.sh").chmod(0o755)
        git(self.dir, "init", "-q", "-b", "main", origin)
        git(origin, "add", "-A")
        git(origin, "commit", "-q", "-m", "one")
        git(self.dir, "clone", "-q", origin, clone)

        bin = home / ".local/bin"  # first in the PATH that the script sets
        bin.mkdir(parents=True)
        for name, script in {
            "curl": '[ ! -e "$HOME/offline" ] || exit 6\nfor arg; do printf "%s\\0" "$arg"; done >> "$HOME/sent"\n',
            "scutil": "echo my-mac\n",
        }.items():
            (bin / name).write_text("#!/bin/sh\n" + script)
            (bin / name).chmod(0o755)
        dsn, sent = home / ".config/dotfiles/sentry-dsn", home / "sent"
        dsn.parent.mkdir(parents=True)

        def pull(ok):
            """Runs it, and returns the check-ins it sent and what it printed."""
            sent.unlink(missing_ok=True)
            env = {**os.environ, "HOME": str(home)}
            done = subprocess.run([clone / "templates/bin/dotfiles-pull"], capture_output=True, text=True, env=env)
            self.assertEqual(done.returncode == 0, ok, done.stderr)
            args = sent.read_text().split("\0") if sent.exists() else []
            for url in [arg for arg in args if arg.startswith("https:")]:
                self.assertEqual(url, "https://o1.ingest.us.sentry.io/api/42/cron/dotfiles-update/abc123/")
            return [json.loads(arg) for arg in args if arg.startswith("{")], done.stdout

        self.assertEqual(pull(ok=True), ([], ""))  # no DSN on this machine
        dsn.write_text("nonsense\n")
        sends, printed = pull(ok=True)
        self.assertEqual(sends, [])
        self.assertIn("not a DSN", printed)

        dsn.write_text("https://abc123@o1.ingest.us.sentry.io/42\n")
        [start, end], _ = pull(ok=True)
        self.assertEqual((start["status"], end["status"]), ("in_progress", "ok"))
        self.assertEqual((start["environment"], end["environment"]), ("my-mac", "my-mac"))
        self.assertEqual(start["check_in_id"], end["check_in_id"])
        self.assertRegex(start["check_in_id"], r"^[0-9a-fA-F-]{36}$")
        self.assertIn("schedule", start["monitor_config"])
        [again, _], _ = pull(ok=True)
        self.assertNotEqual(again["check_in_id"], start["check_in_id"])

        (home / "offline").touch()
        self.assertIn("Could not report", pull(ok=True)[1])
        (home / "offline").unlink()

        (home / "fail").touch()
        self.assertEqual(pull(ok=False)[0][-1]["status"], "error")
        (home / "fail").unlink()
        origin.rename(self.dir / "moved")
        self.assertEqual(pull(ok=False)[0][-1]["status"], "error")  # can't fetch


class BashHookTest(TempDirTest):
    """The hooks that check a Bash command before it runs. Exit 2 stops it, and Claude sees stderr."""

    def hook(self, name, command, cwd=None):
        event = {"cwd": str(cwd or self.dir), "tool_input": {"command": command}}
        hook = ROOT / "templates/.claude" / name
        return subprocess.run([hook], input=json.dumps(event), capture_output=True, text=True)

    def test_stops_a_pr_that_is_not_a_draft(self):
        for command in [
            "gh pr create --fill",
            'git push && GH_TOKEN=x gh pr create --title "a; b"',
            "url=$(gh pr create --fill 2>&1)",
            "# don't\ngh pr create",
            'gh pr create --body "explains --draft"',
            "gh pr create --body \"$(cat <<'EOF'\nit's --draft\nEOF\n)\"",
        ]:
            with self.subTest(command):
                result = self.hook("require-draft-pr.sh", command)
                self.assertEqual(result.returncode, 2)
                self.assertIn("Add --draft", result.stderr)

    def test_allows_drafts_and_other_commands(self):
        for command in [
            "gh pr create --draft --fill",
            "gh pr create -fd",
            'gh pr create \\\n  --title "a b" \\\n  --draft',
            "gh pr create --draft=false --fill",
            "gh pr list",
            'git commit -m "explain\ngh pr create"',
            "cat > notes.md <<'EOF'\ngh pr create\nEOF",
            'rg "gh pr create"',
        ]:
            with self.subTest(command):
                result = self.hook("require-draft-pr.sh", command)
                self.assertEqual((result.returncode, result.stderr), (0, ""))

    def test_stops_the_wrong_package_manager(self):
        (self.dir / ".git").mkdir()
        (self.dir / "package.json").write_text('{"packageManager": "pnpm@11.0.0"}')
        old, new, nested = self.dir / "old", self.dir / "new", self.dir / "packages/a b"
        for folder in (old, new, nested):
            folder.mkdir(parents=True)
        (old / "yarn.lock").touch()
        (new / "package.json").write_text('{"packageManager": "bun@2.0.0"}')
        (new / "package-lock.json").touch()

        def check(command, cwd=self.dir):
            return self.hook("check-package-manager.sh", command, cwd).stderr.partition(". ")[0]

        pnpm = "This project uses pnpm, not "
        for command, cwd, message in [
            ("npm install", self.dir, pnpm + "npm"),
            ("npm --silent i -D x", nested, pnpm + "npm"),
            ("git pull && CI=1 yarn", self.dir, pnpm + "yarn"),
            ("npm ci", new, "This project uses bun, not npm"),
            ("cd old && pnpm add x", self.dir, "This project uses yarn, not pnpm"),
            (f"npm --prefix {old} install", self.dir, "This project uses yarn, not npm"),
            (f'cd "{old}"; bun add x', Path("/"), "This project uses yarn, not bun"),
            ("pnpm install", self.dir, ""),
            ("corepack pnpm add x", nested, ""),
            ("cd old && yarn", self.dir, ""),
            ("npm install -g x", self.dir, ""),
            ("npm run build && npm view x", self.dir, ""),
            ("yarn build", self.dir, ""),
            ('cd "$(mktemp -d)" && npm install x', self.dir, ""),
            ('git commit -m "use npm install"', self.dir, ""),
        ]:
            with self.subTest(command):
                self.assertEqual(check(command, cwd), message)

        # The project ends at the git root, and a new project has nothing to match
        (old / ".git").mkdir()
        (old / "yarn.lock").unlink()
        self.assertEqual(check("npm install", old), "")
        (old / "yarn.lock").touch()
        (old / "package-lock.json").touch()
        self.assertEqual(check("npm install", old), "")
        self.assertEqual(check("pnpm install", old), "This project uses yarn or npm, not pnpm")


if __name__ == "__main__":
    unittest.main()
