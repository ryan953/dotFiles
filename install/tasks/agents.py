import json

import config
from lib import log
from lib.fetch import ensure_repo
from lib.platform import HOME
from lib.shell import output, run
from lib.skills import link_skills, prune_skills
from lib.task import task


# Clones each repo into ~/.agents/sources and links its skills from there. Claude
# Code reads ~/.claude/skills, and other agents read ~/.agents/skills.
@task("skills", on="darwin")
def skills():
    agents = HOME / ".agents"
    folders = [agents / "skills", HOME / ".claude/skills"]
    wanted, failures = {}, []
    for repo, patterns in config.SKILLS:
        checkout = agents / "sources" / repo.repo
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


@task("claude", on="darwin", attended="updates itself")
def claude():
    run(t"curl -fsSL https://claude.ai/install.sh | bash")


@task("claude-plugins", on="darwin", needs=["claude"])
def claude_plugins():
    run(t"claude plugin marketplace add anthropics/claude-plugins-official")
    run(t"claude plugin marketplace update claude-plugins-official")
    installed = {plugin["id"] for plugin in json.loads(output(t"claude plugin list --json"))}
    for name in config.CLAUDE_PLUGINS:
        plugin = f"{name}@claude-plugins-official"
        # Installing also turns a plugin on, so don't do that to one that was turned off
        run(t"claude plugin {'update' if plugin in installed else 'install'} {plugin}")
