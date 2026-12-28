from collections.abc import Callable
from dataclasses import dataclass, replace
from subprocess import CalledProcessError

from lib import log
from lib.platform import PLATFORM


class Skip(Exception):
    """Raise inside a task to end it early without it counting as a failure."""


@dataclass(frozen=True)
class Task:
    name: str
    run: Callable[[], None]
    on: str | None
    needs: tuple[str, ...]
    attended: str | None


@dataclass(frozen=True)
class Step:
    name: str
    description: str
    tasks: list[Task]


@dataclass(frozen=True)
class Result:
    id: str
    status: str  # "ok" | "skipped" | "blocked" | "failed"
    reason: str = ""


# Things only a person can settle, for the closing summary. Tasks append to it.
attention: list[str] = []

# Longer notes to print after the summary. Tasks append to it.
closing: list[str] = []


@dataclass
class Mode:
    update: bool = False  # nobody is there: no sudo, no prompts


mode = Mode()


def task(
    name: str, on: str | None = None, needs: tuple[str, ...] | list[str] = (), attended: str | None = None
):
    """One thing to install or set up.

        @task("fzf")                         on every OS
        @task("touch-id", on="darwin")       left out on Linux

    Two functions can share a name to give a task a flavor for each OS.

    `needs` names tasks that must not have failed earlier in the same run. It does
    not pull them in: `install.sh agents` won't reinstall Homebrew first.

    `attended` says why a task must not run by itself. `install.sh --update` runs
    every hour, and leaves out the tasks that have it.
    """
    return lambda function: Task(name, function, on, tuple(needs), attended)


def step(name: str, description: str, tasks: list[Task]) -> Step:
    """A named group of tasks, which is what the command line selects."""
    return Step(name, description, [t for t in tasks if t.on in (None, PLATFORM)])


def select(steps: list[Step], names: list[str]) -> list[Step]:
    """Resolves `link` or `packages:homebrew` arguments, in the order steps are declared."""
    if not names:
        return steps
    known = {s.name for s in steps} | {f"{s.name}:{t.name}" for s in steps for t in s.tasks}
    if unknown := [name for name in names if name not in known]:
        raise ValueError(f"Unknown step: {', '.join(unknown)}")
    selected = [
        s if s.name in names else replace(s, tasks=[t for t in s.tasks if f"{s.name}:{t.name}" in names])
        for s in steps
    ]
    return [s for s in selected if s.tasks]


def unattended(steps: list[Step]) -> list[Step]:
    """Drops the tasks that need sudo or a person."""
    kept = [replace(s, tasks=[t for t in s.tasks if not t.attended]) for s in steps]
    return [s for s in kept if s.tasks]


def run_steps(steps: list[Step]) -> list[Result]:
    """Runs everything. A failure is recorded and only stops the tasks that need it."""
    results = []
    broken = set()
    for s in steps:
        for t in s.tasks:
            id = f"{s.name}:{t.name}"
            log.heading(id)
            if blocker := next((need for need in t.needs if need in broken), None):
                broken.add(t.name)
                log.warn(f"Skipped, {blocker} failed")
                results.append(Result(id, "blocked", f"needs {blocker}"))
                continue
            try:
                t.run()
                results.append(Result(id, "ok"))
            except Skip as reason:
                log.info(f"Skipped: {reason}")
                results.append(Result(id, "skipped", str(reason)))
            except Exception as err:
                broken.add(t.name)
                log.error(describe(err))
                results.append(Result(id, "failed", describe(err)))
    return results


def describe(err: Exception) -> str:
    """One line. For a command: its exit code, and the last thing it said if we captured that."""
    if not isinstance(err, CalledProcessError):
        return str(err) or type(err).__name__
    lines = (err.stderr or "").strip().splitlines()
    return f"exit {err.returncode}" + (f": {lines[-1]}" if lines else "")
