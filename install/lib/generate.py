from hashlib import sha256
from pathlib import Path

from lib.files import backup, read_if_exists, write_atomic
from lib.shell import output


def digest(content: str) -> str:
    return sha256(content.encode()).hexdigest()


def generate(source: Path, dest: Path, written: dict[str, str]) -> Path | None:
    """Runs an executable generator and writes its stdout to dest.

    dest is untouched when the generator fails or prints nothing. `written` maps
    dest to the hash of what we last put there. Anything else found at dest is
    somebody's own edit and is backed up first.
    """
    content = output(t"{source}")
    if not content.strip():
        raise RuntimeError(f"{source} printed nothing")

    current = read_if_exists(dest)
    saved = None
    if current != content:
        if current and written.get(str(dest)) != digest(current):
            saved = backup(dest)
        write_atomic(dest, content)
    written[str(dest)] = digest(content)
    return saved
