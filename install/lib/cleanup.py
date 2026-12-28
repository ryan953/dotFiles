from pathlib import Path

from lib.files import exists


def find_leftovers(home: Path, removed_links: list[str], removed: list[str]) -> list[str]:
    """The paths, relative to home, that are still there."""
    broken = [p for p in removed_links if (home / p).is_symlink() and not (home / p).exists()]
    return sorted(broken + [p for p in removed if exists(home / p)])


def removal_command(home: Path, path: str) -> str:
    """What to paste into a shell to remove it. Paths come from config.py and need no quoting."""
    file = home / path
    if file.is_dir() and not file.is_symlink():
        return f"rm -rf ~/{path}"
    if path.startswith("Library/LaunchAgents/"):
        return f"launchctl bootout gui/$UID/{file.stem}; rm ~/{path}"
    return f"rm ~/{path}"
