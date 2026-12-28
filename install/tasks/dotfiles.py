import json
import os
from pathlib import Path

from config import ONLY
from lib import log
from lib.files import exists, for_platform, list_files, read_if_exists, write_atomic
from lib.generate import generate
from lib.link import adopt, force_link, inspect, link
from lib.platform import HOME, PLATFORM, ROOT, tilde
from lib.shell import ask, output
from lib.task import Skip, attention, describe, mode, task


def entries(folder: str) -> list[tuple[Path, Path]]:
    """(source, dest) for every file of templates/ or generators/ used on this OS."""
    files = for_platform(list_files(ROOT / folder), ONLY, PLATFORM)
    return [(ROOT / folder / file, HOME / file) for file in files]


@task("templates")
def link_templates():
    linked = new = conflicts = 0
    for source, dest in entries("templates"):
        match link(source, dest):
            case "linked":
                linked += 1
            case "conflict":
                conflicts += 1
                name = tilde(dest)
                log.warn(f"Left alone, differs from the repo: {name}")
                attention.append(f"{name} is not linked: ./install.sh link --diff {name}, then --adopt it or --force it")
            case _:
                new += 1
                log.info(f"Linked: {tilde(dest)}")
    log.info(f"{linked} already linked, {new} newly linked, {conflicts} left alone")


# Saved, so that a later clone of a work repo doesn't change what this host is
@task("profile")
def host_profile():
    log.info(f"This host is: {output(t'{ROOT}/templates/bin/dotfiles-profile --init').strip()}")


@task("configs", needs=["profile"])
def generate_configs():
    # Remembers what we wrote, to tell our own output from an edit made since.
    state_file = HOME / ".local/state/dotfiles/generated.json"
    written = json.loads(read_if_exists(state_file) or "{}")
    failures = []
    for source, dest in entries("generators"):
        try:
            # Claude saves its own changes in ~/.claude/settings.json. An hourly run
            # must not undo them before claude-settings-drift can list them.
            if saved := generate(source, dest, written, keep_edits=mode.update):
                log.warn(f"Backed up: {tilde(saved)}")
            log.info(f"Generated: {tilde(dest)}")
        except Skip as reason:
            log.warn(f"Left alone, {reason}: {tilde(dest)}")
        except Exception as err:
            failures.append(tilde(dest))
            log.error(f"Kept the old {tilde(dest)}: {describe(err)}")
    write_atomic(state_file, json.dumps(written, indent=2) + "\n")
    if failures:
        raise RuntimeError(f"could not generate {', '.join(failures)}")


# The `link --check`, `--diff`, `--adopt` and `--force` options. Each returns an exit code.


def check_links() -> int:
    wrong = 0
    for source, dest in entries("templates"):
        state = inspect(source, dest)
        if state != "linked":
            wrong += 1
            log.warn(f"{state:<8} {tilde(dest)}")
    log.info(f"{wrong} not linked" if wrong else "Everything is linked")
    return 1 if wrong else 0


def diff_link(file: str) -> int:
    source, dest = find(file)
    print(ask(t"diff -u {source} {dest}").stdout, end="")
    return 0


def adopt_link(file: str) -> int:
    source, dest = find(file)
    # git is the undo for this, so it has to know the version being replaced.
    status = ask(t"git -C {ROOT} status --porcelain -- {source}")
    if status.returncode != 0 or status.stdout:
        raise RuntimeError(f"Commit or discard the changes to {source} first")
    adopt(source, dest)
    log.info(f"{tilde(dest)} is now in the repo, and linked. Review it with git diff.")
    return 0


def force_link_to(file: str) -> int:
    source, dest = find(file)
    if saved := force_link(source, dest):
        log.info(f"Backed up: {tilde(saved)}")
    log.info(f"Linked: {tilde(dest)}")
    return 0


def find(file: str) -> tuple[Path, Path]:
    # abspath, because resolve() would follow the link we are looking for
    dest = Path(os.path.abspath(Path(file).expanduser()))
    entry = next((e for e in entries("templates") if e[1] == dest), None)
    if not entry:
        raise RuntimeError(f"{file} is not one of the linked files")
    if not exists(dest):
        raise RuntimeError(f"{file} does not exist. Run: ./install.sh link")
    return entry
