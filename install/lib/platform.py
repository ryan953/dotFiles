import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOME = Path.home()

# DOTFILES_PLATFORM lets the tests walk the macOS tasks on Linux.
PLATFORM = os.environ.get("DOTFILES_PLATFORM", sys.platform)  # "darwin" | "linux"
ARM = os.uname().machine in ("arm64", "aarch64")


def tilde(file: Path) -> str:
    return f"~/{file.relative_to(HOME)}" if file.is_relative_to(HOME) else str(file)


# Tools installed during a run land in these, and the shell that started us may
# not have them on its PATH yet. Listing them up front, before they exist, means
# no task has to care which earlier task installed what it needs.
def extend_path() -> None:
    dirs = [f"{HOME}/bin", f"{HOME}/.local/bin"]
    if PLATFORM == "darwin":
        prefix = "/opt/homebrew" if ARM else "/usr/local"
        dirs += [f"{prefix}/bin", f"{prefix}/sbin"]
    current = os.environ["PATH"].split(":")
    os.environ["PATH"] = ":".join([d for d in dirs if d not in current] + current)
