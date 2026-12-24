import re

import config
from lib import log
from lib.fetch import ensure_repo
from lib.platform import HOME
from lib.shell import ask, run
from lib.task import task


@task("fzf")
def fzf():
    ensure_repo(config.FZF.url, HOME / ".fzf", config.FZF.ref)
    run(t"{HOME}/.fzf/install --key-bindings --completion --no-update-rc")


@task("tmux")
def tmux():
    failures = []
    for plugin in config.TMUX_PLUGINS:
        try:
            ensure_repo(plugin.url, HOME / ".tmux" / plugin.name, plugin.ref)
            log.info(plugin.name)
        except Exception:
            failures.append(plugin.name)
    if failures:
        raise RuntimeError(f"could not fetch {', '.join(failures)}")


@task("vim")
def vim():
    bundle = HOME / ".vim/bundle"
    vimrc = HOME / ".vimrc"
    # Not pinned: Vundle can't pin plugins, and it updates itself along with them.
    ensure_repo("https://github.com/VundleVim/Vundle.vim.git", bundle / "Vundle.vim")
    # -es: no screen and no "press enter", which .vimrc causes the first time by
    # naming a colorscheme that isn't installed yet. Vim's exit code reports that
    # error too, so look for the plugins instead.
    ask(t"vim -es -u {vimrc} -i NONE -c PluginInstall! -c qall")
    wanted = re.findall(r"^Plugin '([^']+)'", vimrc.read_text(), re.MULTILINE)
    present = {folder.name for folder in bundle.iterdir()}
    names = [name.split("/")[-1].removesuffix(".git") for name in wanted]
    if missing := [name for name in names if name not in present]:
        raise RuntimeError(f"vim did not install {', '.join(missing)}")
    log.info(f"{len(present)} plugins in ~/.vim/bundle")


# File dependency for the `z` Oh-My-Zsh plugin (loaded via zinit)
@task("z")
def z():
    (HOME / ".z").touch()
