import os
from getpass import getuser
from pathlib import Path

from lib.platform import HOME
from lib.shell import ask, run, sudo
from lib.task import Skip, task

# Both run ~/bin/dotfiles-pull every hour.


@task("auto-pull", on="darwin", needs=["templates", "configs"])
def launchd():
    label = "com.ryan953.dotfiles.pull"
    domain = f"gui/{os.getuid()}"
    # launchd only reads a plist when it is loaded, so reload it every time
    ask(t"launchctl bootout {domain}/{label}")
    run(t"launchctl bootstrap {domain} {HOME}/Library/LaunchAgents/{label}.plist")


@task("auto-pull", on="linux", needs=["templates", "configs"])
def systemd():
    if not Path("/run/systemd/system").exists():
        raise Skip("systemd is not running")
    user = getuser()
    # Without lingering, user timers only run while the user is logged in
    if ask(t"loginctl show-user {user} --property=Linger --value").stdout.strip() != "yes":
        run(t"{sudo()} loginctl enable-linger {user}")
    run(t"systemctl --user daemon-reload")
    run(t"systemctl --user enable --now dotfiles-pull.timer")
