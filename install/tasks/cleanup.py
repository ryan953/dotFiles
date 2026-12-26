import config
from lib.cleanup import find_leftovers, removal_command
from lib.platform import HOME
from lib.shell import ask, has
from lib.task import Skip, closing, task


# Only reports. Deleting is left to whoever reads it.
@task("leftovers", attended="only reports")
def leftovers():
    paths = find_leftovers(HOME, config.REMOVED_LINKS, config.REMOVED)
    installed = ask(t"brew list --cask").stdout.split() if has("brew") else []
    casks = [name for name in config.REMOVED_CASKS if name in installed]
    if not paths and not casks:
        raise Skip("nothing to clean up")
    closing.append(
        "\n".join([
            f"Extra files, folders and apps to cleanup: {', '.join([f'~/{path}' for path in paths] + casks)}",
            "Nothing was deleted. To remove them, run:",
            "",
            *(f"  {removal_command(HOME, path)}" for path in paths),
            *(f"  brew uninstall --cask {name}" for name in casks),
        ])
    )
