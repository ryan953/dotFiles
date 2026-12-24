import os
import shlex
import shutil
import subprocess
from string.templatelib import Interpolation, Template

# Commands are t-strings, so they read like shell but every {value} is quoted:
#   run(t"git clone {url} {dest}")
# A list becomes separate arguments, and an empty one disappears.


def render(command: Template) -> str:
    if not isinstance(command, Template):
        raise TypeError('a command must be a t"..." string, or its values would not be quoted')
    return "".join(quote(part) if isinstance(part, Interpolation) else part for part in command)


def quote(part: Interpolation) -> str:
    if part.conversion or part.format_spec:
        raise TypeError(f"format {{{part.expression}}} before putting it in a command")
    if isinstance(part.value, (list, tuple)):
        return shlex.join(str(item) for item in part.value)
    return shlex.quote(str(part.value))


def bash(command: Template, **options) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", "-euo", "pipefail", "-c", render(command)], text=True, **options)


def run(command: Template) -> None:
    """Do something: output goes to the terminal and prompts work."""
    bash(command, check=True)


def output(command: Template) -> str:
    """Do something for what it prints."""
    return bash(command, check=True, stdin=subprocess.DEVNULL, capture_output=True).stdout


def ask(command: Template) -> subprocess.CompletedProcess:
    """Ask something: output is captured, and a failure is left to the caller."""
    return bash(command, stdin=subprocess.DEVNULL, capture_output=True)


def has(command: str) -> bool:
    return shutil.which(command) is not None


def sudo() -> list[str]:
    """Use as: run(t"{sudo()} apt-get update"). Empty when already root."""
    if os.getuid() == 0:
        return []
    if has("sudo"):
        return ["sudo"]
    raise RuntimeError("needs root, and sudo is not installed")


def require(command: str) -> None:
    if not has(command):
        raise RuntimeError(f"{command} is not installed")
