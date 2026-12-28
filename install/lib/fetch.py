import re
from pathlib import Path
from tempfile import TemporaryDirectory

from lib import log
from lib.files import exists, list_files
from lib.pins import Binary
from lib.platform import HOME
from lib.shell import ask, run


def ensure_repo(url: str, dest: Path, ref: str | None = None) -> None:
    """Clones a repo, or updates the clone that is already there.

    With a ref (a tag or a commit) it ends up exactly there. The clone stays on its
    branch and keeps its history, so the older scripts can still `git pull` it.
    """
    if not exists(dest):
        run(t"git clone --quiet --filter=blob:none {url} {dest}")
    elif not ref:
        run(t"git -C {dest} pull --ff-only --quiet")
    if not ref:
        return

    head = ask(t"git -C {dest} rev-parse HEAD").stdout
    pinned = ask(t"git -C {dest} rev-parse --verify --quiet {ref + '^{commit}'}").stdout
    if head == pinned:
        return
    if not pinned:
        shallow = ask(t"git -C {dest} rev-parse --is-shallow-repository").stdout.strip() == "true"
        run(t"git -C {dest} fetch --quiet --tags {['--unshallow'] if shallow else []} origin")
    # --keep stops rather than discard local edits
    run(t"git -C {dest} reset --quiet --keep {ref}")


def install_from_tarball(url: str, name: str, folder: Path) -> None:
    """Downloads a .tar.gz and installs the named executable out of it."""
    with TemporaryDirectory() as tmp:
        run(t"curl -fsSL {url} | tar -xzf - -C {tmp}")
        found = next((f for f in list_files(Path(tmp)) if Path(f).name == name), None)
        if not found:
            raise RuntimeError(f"no {name} in {url}")
        folder.mkdir(parents=True, exist_ok=True)
        run(t"install -m 755 {tmp}/{found} {folder}/{name}")


def ensure_binary(binary: Binary, folder: Path = HOME / ".local/bin") -> None:
    """Installs a pinned release binary unless that version is already here."""
    name, version = binary.bin, binary.pin.version
    installed = ask(t"{folder}/{name} --version").stdout
    if version in (word.removeprefix("v") for word in re.split(r"[\s,]+", installed)):
        log.info(f"{name} {version} already installed")
        return
    install_from_tarball(binary.pin.release_url(f"{binary.archive}.tar.gz"), name, folder)
    log.info(f"Installed {name} {version}")
