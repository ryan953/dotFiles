import fcntl
import os
import stat
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


def list_files(root: Path) -> list[str]:
    """Files (and symlinks) under root, as sorted relative paths."""
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_symlink() or not p.is_dir())


def exists(file: Path) -> bool:
    """Whether anything is there. Sees dangling links, unlike Path.exists()."""
    return os.path.lexists(file)


def read_if_exists(file: Path) -> str | None:
    try:
        return file.read_text()
    except FileNotFoundError:
        return None


def backup(file: Path) -> Path:
    """Moves file aside under a name no earlier backup can have. Returns that name."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    dest = Path(f"{file}.{stamp}.bak")
    n = 1
    while exists(dest):
        dest = Path(f"{file}.{stamp}-{n}.bak")
        n += 1
    return file.rename(dest)


@contextmanager
def lock(file: Path, wait: bool):
    """Holds a lock that goes away with the process. Yields False if it is taken and wait is off."""
    file.parent.mkdir(parents=True, exist_ok=True)
    with file.open("w") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if not wait:
                yield False
                return
            print("Waiting for the hourly update to finish...")
            fcntl.flock(handle, fcntl.LOCK_EX)
        yield True


def write_atomic(file: Path, content: str) -> None:
    """Writes beside the target and renames, so a crash never leaves half a file."""
    file.parent.mkdir(parents=True, exist_ok=True)
    mode = stat.S_IMODE(file.lstat().st_mode) if exists(file) else 0o644
    tmp = Path(f"{file}.{os.getpid()}.tmp")
    tmp.touch(mode=mode)
    tmp.write_text(content)
    tmp.replace(file)


def for_platform(files: list[str], only: dict[str, list[str]], platform: str) -> list[str]:
    """Drops the files config.py reserves for the other OS.

    A rule ending in / covers a directory; anything else is an exact path.
    """
    others = [rule for os_name, rules in only.items() if os_name != platform for rule in rules]
    return [f for f in files if not any(f.startswith(r) if r.endswith("/") else f == r for r in others)]
