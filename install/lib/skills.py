from pathlib import Path

from lib import log
from lib.files import backup, exists
from lib.link import link
from lib.platform import tilde


def link_skills(wanted: dict[str, Path], folder: Path, aside: Path) -> None:
    """Links each wanted skill, {name: source}, into a folder that agents read.

    A folder of the same name is moved to `aside`, because agents would load a
    backup left beside it as one more skill. A link to somewhere else stays.
    """
    for name, source in sorted(wanted.items()):
        dest = folder / name
        if link(source, dest) != "conflict":
            continue
        if dest.is_symlink():
            log.warn(f"Left alone, links to {dest.readlink()}: {tilde(dest)}")
            continue
        aside.mkdir(parents=True, exist_ok=True)
        if exists(aside / name):
            backup(aside / name)
        dest.rename(aside / name)
        log.warn(f"Moved {tilde(dest)} to {tilde(aside / name)}")
        link(source, dest)


def prune_skills(wanted: dict[str, Path], folder: Path, sources: Path) -> None:
    """Removes links to skills that are no longer wanted: ours, and any that dangle."""
    for entry in folder.iterdir():
        if entry.name in wanted or not entry.is_symlink():
            continue
        if entry.readlink().is_relative_to(sources) or not entry.exists():
            entry.unlink()
            log.info(f"Removed {tilde(entry)}")
