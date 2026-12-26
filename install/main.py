import argparse
import sys

from lib import log
from lib.files import exists, lock
from lib.platform import HOME, extend_path
from lib.task import attention, closing, describe, mode, run_steps, select, unattended
from steps import STEPS
from tasks.dotfiles import adopt_link, check_links, diff_link, force_link_to


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="./install.sh",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="With no arguments, runs every step:\n" + "\n".join(f"  {s.name:<10} {s.description}" for s in STEPS),
    )
    parser.add_argument("steps", nargs="*", metavar="step | step:task")
    parser.add_argument("--list", action="store_true", help="show the tasks in each step, without running them")
    parser.add_argument(
        "--update", action="store_true", help="leave out what needs sudo or a person. ~/bin/dotfiles-pull runs this hourly"
    )
    link = parser.add_argument_group("options for link").add_mutually_exclusive_group()
    link.add_argument("--check", action="store_true", help="report files that aren't linked. Exits 1 if there are any")
    link.add_argument("--diff", metavar="FILE", help="compare a file in ~ with the repo's version")
    link.add_argument("--adopt", metavar="FILE", help="copy a file from ~ into the repo, then link it")
    link.add_argument("--force", metavar="FILE", help="back up a file in ~, then link the repo's version")
    args = parser.parse_intermixed_args()
    if (args.check or args.diff or args.adopt or args.force) and args.steps != ["link"]:
        parser.error("--check, --diff, --adopt and --force go with the link step: ./install.sh link --check")
    return args


def main() -> int:
    args = parse_args()
    extend_path()

    if args.check:
        return check_links()
    if args.diff:
        return diff_link(args.diff)
    if args.adopt:
        return adopt_link(args.adopt)
    if args.force:
        return force_link_to(args.force)

    selected = select(STEPS, args.steps)
    if args.update:
        mode.update = True
        selected = unattended(selected)
    if args.list:
        for s in selected:
            print(s.name, *(f"  {s.name}:{t.name}" for t in s.tasks), sep="\n")
        return 0

    # Two runs at once would fight over brew's and git's own locks
    with lock(HOME / ".local/state/dotfiles/install.lock", wait=not args.update) as locked:
        if not locked:
            log.info("Another install is running")
            return 0
        results = run_steps(selected)
    summarize(results)
    return 1 if any(r.status == "failed" for r in results) else 0


def summarize(results) -> None:
    log.heading("Summary")
    marks = {"ok": log.green("✔"), "skipped": log.dim("-"), "blocked": log.yellow("✘"), "failed": log.red("✘")}
    for r in results:
        print(f" {marks[r.status]} {r.id}" + (log.dim(f" ({r.reason})") if r.reason else ""))
    if attention:
        print("\nNeeds a decision from you:")
        for text in attention:
            print(f" {log.yellow('!')} {text}")
    for text in closing:
        print(f"\n{text}")
    print("\nExtend this setup by editing:")
    for name in (".zprofile", ".gitconfig.local", ".ssh/config.local", ".config/dotfiles/ntfy-topic"):
        print(f" {log.green('✔') if exists(HOME / name) else log.red('✘')} ~/{name}")
    print("\nStart a new zsh session to load changes.")


if __name__ == "__main__":
    # Keeps our lines in order with the output of commands when piped to a file
    sys.stdout.reconfigure(line_buffering=True)
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as err:
        log.error(describe(err))
        sys.exit(1)
