from getpass import getuser

from lib.platform import HOME, ROOT
from lib.shell import ask, run
from lib.task import Skip, task


@task("default-shell", on="darwin", attended="needs sudo")
def default_shell():
    zsh = "/bin/zsh"  # macOS's own, which can't be uninstalled from under a login shell
    if ask(t"dscl . -read {HOME} UserShell").stdout.replace("UserShell:", "").strip() == zsh:
        raise Skip(f"already {zsh}")
    # chsh asks for the password itself; through sudo it can use Touch ID
    run(t"sudo chsh -s {zsh} {getuser()}")


@task("defaults", on="darwin", attended="needs sudo, and restarts the Dock and Finder")
def system_defaults():
    # Its last command is a killall, so its exit code says nothing.
    run(t"{ROOT}/install-osx.sh || true")
