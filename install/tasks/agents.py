import json

import config
from lib import log
from lib.fetch import ensure_repo
from lib.platform import HOME
from lib.shell import has, output, run
from lib.skills import link_skills, prune_skills
from lib.task import Skip, describe, task


# Clones each repo into ~/.agents/sources and links its skills from there. Claude
# Code reads ~/.claude/skills, and other agents read ~/.agents/skills.
@task("skills")
def skills():
    agents = HOME / ".agents"
    folders = [agents / "skills", HOME / ".claude/skills"]
    wanted, failures = {}, []
    for repo, patterns in config.SKILLS:
        checkout = agents / "sources" / repo.repo
        local = HOME / config.LOCAL_SKILLS.get(repo.repo, "")
        if repo.repo in config.LOCAL_SKILLS and local.is_dir():
            checkout = local  # somebody works in it, so don't pull
        else:
            try:
                ensure_repo(repo.url, checkout, repo.ref)
            except Exception:
                failures.append(repo.repo)
        for pattern in patterns:
            found = {skill.parent.name: skill.parent for skill in checkout.glob(f"{pattern}/SKILL.md")}
            if not found:
                failures.append(f"{repo.repo}/{pattern}")
            wanted |= found
    for folder in folders:
        link_skills(wanted, folder, agents / "replaced-skills")
        # After a failure, a skill that is missing may still be wanted
        if not failures:
            prune_skills(wanted, folder, agents / "sources")
    log.info(f"{len(wanted)} skills linked")
    if failures:
        raise RuntimeError(f"could not get {', '.join(failures)}")


@task("claude", attended="updates itself")
def claude():
    if has("claude"):
        raise Skip("already installed, and it updates itself")
    run(t"curl -fsSL https://claude.ai/install.sh | bash")


# The generated settings say which plugins this host's profile turns on. The
# marketplaces have no versions to pin.
@task("claude-plugins", needs=["claude"])
def claude_plugins():
    if not has("claude"):
        raise Skip("Claude Code is not installed yet")
    settings = json.loads((HOME / ".claude/settings.json").read_text())
    failures = []

    def attempt(name, command):
        try:
            run(command)
        except Exception as err:
            failures.append(name)
            log.error(f"{name}: {describe(err)}")

    markets = settings.get("extraKnownMarketplaces", {})
    for name, market in markets.items():
        where = market["source"].get("repo") or market["source"]["path"]
        attempt(name, t"claude plugin marketplace add {where} && claude plugin marketplace update {name}")
    installed = {plugin["id"] for plugin in json.loads(output(t"claude plugin list --json"))}
    for name, enabled in settings.get("enabledPlugins", {}).items():
        # Installing also turns a plugin on, so leave out the ones that are turned off
        if not enabled:
            continue
        # Without its marketplace in the settings, a plugin has to be installed by hand
        if name not in installed and name.rpartition("@")[2] not in markets:
            log.info(f"{name}: skipped, its marketplace is not in the settings")
            continue
        attempt(name, t"claude plugin {'update' if name in installed else 'install'} {name}")
    if failures:
        raise RuntimeError(f"could not install {', '.join(failures)}")
