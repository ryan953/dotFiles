# Testing in Ubuntu

```bash
$ docker build -t ubuntu-zsh .
$ docker run -it --rm -v $(pwd):/home/ryan953/dotFiles ubuntu-zsh
```

Then in the image run:
```bash
$ ~/dotFiles/bootstrap.sh; ~/dotFiles/install-zsh.sh && /bin/zsh
```
# Install
```bash
$ bootstrap.sh && /bin/zsh
```

# iTerm colors:
```bash
curl https://raw.githubusercontent.com/ryan953/dotFiles/main/iterm/ryan953.itermcolors > ~/Documents/ryan953.itermcolors
```

Then import via the iTerm Settings->Profile->Colors panel

# Update Zinit
```bash
$ zinit self-update
$ zinit update --all
```


# Auto-pull

`~/bin/dotfiles-pull` runs hourly and fast-forwards this repo to `main`, then links
new files. It never touches local work, and doesn't install packages. The prompt
shows `dotfiles` when there is something to commit, push or pull by hand.

On macOS a LaunchAgent runs it, starting at the first login after `install-zsh.sh`.
On Linux, turn on the systemd user timer once its files are linked:

```bash
$ systemctl --user daemon-reload
$ systemctl --user enable --now dotfiles-pull.timer
$ sudo loginctl enable-linger "$USER"    # run while logged out too
```


# Python installer (trial)

Runs alongside `bootstrap.sh` and `install-zsh.sh`, which are unchanged.

```bash
$ ./install.sh                 # everything
$ ./install.sh link plugins    # some steps
$ ./install.sh --help
```

`install.sh` only fetches git, uv and Python. The rest is in `install/`, and uses
nothing outside the standard library:

- `config.py`: what to install, and which dotfiles belong to one OS
- `steps.py`: the steps, and the order of their tasks
- `tasks/`: each task, for macOS, Linux or both
- `lib/`: linking, generating, cloning, downloading, running tasks

Commands are t-strings: ``run(t"git clone {url} {dest}")`` is run by bash, with each
value quoted.

Test it in a clean container with `install/test/linux.sh [image]`.

Versions are pinned in `install/config.py`, `install/.python-version` and
`install.sh` (uv). Renovate opens pull requests for them, and the `install`
workflow runs the Linux install on each one. Homebrew, apt, vim plugins and
Claude Code are not pinned.

uv lands in `~/.local/bin`, so it's there for other projects too. The installer
runs on uv's own Python and leaves the machine's `python3` alone.

The `schedule` step turns on [auto-pull](#auto-pull), on Linux too.
