import config
from lib.cleanup import find_leftovers, removal_command
from lib.platform import HOME
from lib.task import Skip, closing, task


# Only reports. Deleting is left to whoever reads it.
@task("leftovers", attended="only reports")
def leftovers():
    found = find_leftovers(HOME, config.REMOVED_LINKS, config.REMOVED)
    if not found:
        raise Skip("nothing to clean up")
    closing.append(
        "\n".join([
            f"Extra files/folders to cleanup: {', '.join(f'~/{path}' for path in found)}",
            "Nothing was deleted. To remove them, run:",
            "",
            *(f"  {removal_command(HOME, path)}" for path in found),
        ])
    )
