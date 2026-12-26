import json
import re
from pathlib import Path
from subprocess import CalledProcessError
from tempfile import TemporaryDirectory

import config
from lib import log
from lib.fetch import ensure_binary
from lib.files import read_if_exists
from lib.platform import ARM, HOME, ROOT, tilde
from lib.shell import ask, has, output, require, run, sudo
from lib.task import Skip, describe, mode, task

# Linux


@task("apt", on="linux", attended="needs sudo")
def apt():
    if not has("apt-get"):
        raise RuntimeError(f"only apt is supported. Install these yourself: {' '.join(config.APT_PACKAGES)}")
    status = "${db:Status-Status} ${Package}\n"
    installed = ask(t"dpkg-query -W -f {status} {config.APT_PACKAGES}").stdout.splitlines()
    missing = [name for name in config.APT_PACKAGES if f"installed {name}" not in installed]
    if not missing:
        raise Skip("everything is installed")
    run(t"{sudo()} apt-get update")
    run(t"{sudo()} env DEBIAN_FRONTEND=noninteractive apt-get install -y {missing}")


@task("locale", on="linux", needs=["apt"], attended="needs sudo")
def locale():
    if re.search(r"^en_US\.utf-?8$", ask(t"locale -a").stdout, re.IGNORECASE | re.MULTILINE):
        raise Skip("en_US.UTF-8 is there")
    run(t"{sudo()} localedef -i en_US -f UTF-8 en_US.UTF-8")


@task("binaries", on="linux")
def binaries():
    failures = []
    for binary in config.LINUX_BINARIES:
        try:
            ensure_binary(binary)
        except Exception as err:
            log.error(f"{binary.bin}: {describe(err)}")
            failures.append(binary.bin)
    if failures:
        raise RuntimeError(f"could not install {', '.join(failures)}")


@task("fnm", on="linux", needs=["apt"])
def fnm():
    folder = HOME / "bin"
    if config.FNM.version in ask(t"{folder}/fnm --version").stdout.split():
        raise Skip(f"{config.FNM.version} is installed")
    folder.mkdir(exist_ok=True)
    with TemporaryDirectory() as tmp:
        run(t"curl -fsSL {config.FNM.release_url(config.FNM_ARCHIVE)} -o {tmp}/fnm.zip")
        run(t"unzip -q {tmp}/fnm.zip -d {tmp}")
        run(t"install -m 755 {tmp}/fnm {folder}/fnm")


# macOS


@task("rosetta", on="darwin", attended="installs a part of macOS")
def rosetta():
    if not ARM:
        raise Skip("not needed on Intel")
    if ask(t"arch -x86_64 /usr/bin/true").returncode == 0:
        raise Skip("already installed")
    run(t"softwareupdate --install-rosetta --agree-to-license")


@task("homebrew", on="darwin", attended="needs sudo")
def homebrew():
    if has("brew"):
        raise Skip("already installed")
    run(t'/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"')


# Every `brew` run resets the sudo timestamp, so each cask that needs root
# prompts again. Touch ID turns those prompts into a touch without storing the
# password anywhere. pam_reattach makes Touch ID work inside tmux, and
# ignore_ssh falls back to the password over SSH.
@task("touch-id", on="darwin", needs=["homebrew"], attended="needs sudo")
def touch_id():
    file = Path("/etc/pam.d/sudo_local")
    reattach = Path(output(t"brew --prefix").strip(), "lib/pam/pam_reattach.so")
    wanted = f"auth       optional       {reattach} ignore_ssh\nauth       sufficient     pam_tid.so\n"
    current = read_if_exists(file)
    if current == wanted:
        raise Skip("already enabled")

    run(t"brew install pam-reattach")
    # A PAM line naming a missing library would be worse than no Touch ID.
    if not reattach.exists():
        raise RuntimeError(f"{reattach} not found")
    if current:
        run(t"sudo cp {file} {file}.bak")
    run(t"printf %s {wanted} | sudo tee {file} > /dev/null")
    run(t"sudo chmod 444 {file}")


def casks_to_leave() -> list[str]:
    """The casks that an update skips.

    Upgrading one replaces an app that may be open, and most apps update themselves.
    Of the ones that are missing, some have an installer that asks for a password.
    """
    wanted = output(t"brew bundle list --cask --file {ROOT}/Brewfile").split()
    installed = output(t"brew list --cask").split()
    missing = [name for name in wanted if name.split("/")[-1] not in installed]
    if not missing:
        return wanted
    info = json.loads(output(t"brew info --json=v2 --cask {missing}"))["casks"]
    passwordless = {cask["token"] for cask in info if not asks_password(cask)}
    return [name for name in wanted if name not in missing or name.split("/")[-1] not in passwordless]


def asks_password(cask: dict) -> bool:
    return any("pkg" in artifact or "installer" in artifact for artifact in cask["artifacts"])


# It carries on after a package fails, and exits 1 at the end. So nothing below
# needs this task: each one checks for the tool it uses instead.
@task("brew-bundle", on="darwin", needs=["homebrew"])
def brew_bundle():
    skip = " ".join(casks_to_leave()) if mode.update else ""
    try:
        run(t"HOMEBREW_BUNDLE_CASK_SKIP={skip} brew bundle --file {ROOT}/Brewfile")
    except CalledProcessError:
        check = f"brew bundle check --verbose --file {tilde(ROOT)}/Brewfile"
        raise RuntimeError(f"some packages failed. To list them: {check}") from None


@task("brew-autoupdate", on="darwin", needs=["homebrew"])
def brew_autoupdate():
    if "installed and running" in ask(t"brew autoupdate status").stdout.lower():
        raise Skip("already running")
    run(t"brew autoupdate start")


@task("brew-drift", on="darwin", needs=["homebrew"], attended="only reports")
def brew_drift():
    run(t"{ROOT}/templates/bin/check-brew-drift.sh")


@task("docker-compose", on="darwin", needs=["homebrew"])
def docker_compose():
    plugin = Path(output(t"brew --prefix").strip(), "opt/docker-compose/bin/docker-compose")
    if not plugin.exists():
        raise RuntimeError("docker-compose is not installed")
    plugins = HOME / ".docker/cli-plugins"
    plugins.mkdir(parents=True, exist_ok=True)
    run(t"ln -sfn {plugin} {plugins}/docker-compose")


@task("alacritty", on="darwin", attended="replaces an app that may be open")
def alacritty():
    app = "/Applications/Alacritty.app"
    version = config.ALACRITTY.version
    if ask(t"defaults read {app}/Contents/Info CFBundleShortVersionString").stdout.strip() == version:
        raise Skip(f"{version} is installed")
    with TemporaryDirectory() as tmp:
        run(t"curl -fsSL {config.ALACRITTY.release_url('Alacritty-{tag}.dmg')} -o {tmp}/Alacritty.dmg")
        run(t"hdiutil attach -quiet -nobrowse -mountpoint {tmp}/mount {tmp}/Alacritty.dmg")
        try:
            run(t"rsync -a --delete {tmp}/mount/Alacritty.app/ {app}/")
        finally:
            run(t"hdiutil detach -quiet {tmp}/mount")


@task("gh-extensions", on="darwin", needs=["homebrew"])
def gh_extensions():
    require("gh")
    # name <tab> owner/repo <tab> version
    rows = [line.split("\t") for line in ask(t"gh extension list").stdout.splitlines()]
    installed = {row[1]: row[2] for row in rows if len(row) > 2}
    for extension in config.GH_EXTENSIONS:
        current = installed.get(extension.repo)
        if current == extension.ref:
            log.info(f"{extension.name} {extension.ref} already installed")
            continue
        # gh won't upgrade a pinned extension, so moving the pin means reinstalling it
        if current is not None:
            run(t"gh extension remove {extension.name}")
        run(t"gh extension install {extension.repo} --pin {extension.ref}")


# Both


def install_node():
    """The latest stable Node, as fnm's default."""
    require("fnm")
    # Not `fnm install --latest`, which also picks alpha releases
    names = [line.split()[0] for line in output(t"fnm ls-remote").splitlines() if line.strip()]
    latest = [name for name in names if re.fullmatch(r"v\d+\.\d+\.\d+", name)][-1]
    run(t"fnm install {latest}")
    run(t"fnm default {latest}")


node_darwin = task("node", on="darwin", needs=["homebrew"])(install_node)
node_linux = task("node", on="linux", needs=["fnm"])(install_node)
