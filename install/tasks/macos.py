import shutil
from getpass import getuser
from pathlib import Path

from lib.platform import HOME, ROOT
from lib.shell import ask, run
from lib.task import Skip, task


@task("default-shell", on="darwin", needs=["brew-bundle"])
def default_shell():
    zsh = shutil.which("zsh")
    if not zsh:
        raise RuntimeError("zsh is not installed")
    if ask(t"dscl . -read {HOME} UserShell").stdout.replace("UserShell:", "").strip() == zsh:
        raise Skip(f"already {zsh}")
    if zsh not in Path("/etc/shells").read_text().splitlines():
        run(t"echo {zsh} | sudo tee -a /etc/shells > /dev/null")
    # chsh asks for the password itself; through sudo it can use Touch ID
    run(t"sudo chsh -s {zsh} {getuser()}")


@task("defaults", on="darwin")
def system_defaults():
    # Its last command is a killall, so its exit code says nothing.
    run(t"{ROOT}/install-osx.sh || true")
