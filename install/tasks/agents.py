import config
from lib.shell import run
from lib.task import task


@task("playwright", on="darwin", needs=["brew-bundle"])
def playwright():
    run(t"npm install -g {config.PLAYWRIGHT}")


@task("dotagents", on="darwin", needs=["brew-bundle"])
def dotagents():
    run(t"npx --yes {config.DOTAGENTS} --user install")


@task("claude", on="darwin")
def claude():
    run(t"curl -fsSL https://claude.ai/install.sh | bash")


@task("claude-plugins", on="darwin", needs=["claude"])
def claude_plugins():
    run(t"claude plugin marketplace add anthropics/claude-plugins-official")
    for name in config.CLAUDE_PLUGINS:
        run(t"claude plugin install {name}@claude-plugins-official")
