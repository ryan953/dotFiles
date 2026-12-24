import os
from pathlib import Path

from lib.files import backup, exists


def inspect(source: Path, dest: Path) -> str:
    """What is at dest, compared with the repo file it should link to:

    linked    already right (also when a parent directory is the link)
    missing   nothing there
    stale     a dangling link, safe to replace
    same      a regular file with the repo's content, safe to replace
    conflict  anything else. Never touched without being told to
    """
    if not exists(dest):
        return "missing"
    try:
        target = dest.resolve(strict=True)
    except OSError:
        return "stale" if dest.is_symlink() else "conflict"
    if target == source.resolve(strict=True):
        return "linked"
    if dest.is_symlink() or not dest.is_file():
        return "conflict"
    return "same" if source.read_bytes() == dest.read_bytes() else "conflict"


def link(source: Path, dest: Path) -> str:
    """Links dest to source when nothing would be lost. Returns the state it found."""
    state = inspect(source, dest)
    if state not in ("linked", "conflict"):
        replace(source, dest)
    return state


def force_link(source: Path, dest: Path) -> Path | None:
    """Takes the repo's version. Returns where the old file went, if there was one."""
    state = inspect(source, dest)
    saved = backup(dest) if state == "conflict" else None
    if state != "linked":
        replace(source, dest)
    return saved


def adopt(source: Path, dest: Path) -> None:
    """Takes the machine's version: copies it into the repo, then links it."""
    state = inspect(source, dest)
    if state == "conflict":
        if not dest.is_file():
            raise RuntimeError(f"{dest} is not a file")
        source.write_bytes(dest.read_bytes())  # keeps the repo file's mode
    if state != "linked":
        replace(source, dest)


def replace(source: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(f"{dest}.{os.getpid()}.tmp")
    tmp.symlink_to(source)
    tmp.replace(dest)
