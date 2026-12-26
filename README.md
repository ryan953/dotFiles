# Install

On a new machine:

```bash
$ bash -c "$(curl -fsSL https://raw.githubusercontent.com/ryan953/dotFiles/main/install.sh)"
```

From a checkout:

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
workflow runs the Linux install on each one. Homebrew, apt, vim plugins,
Node and Claude Code are not pinned.

uv lands in `~/.local/bin`, so it's there for other projects too. The installer
runs on uv's own Python and leaves the machine's `python3` alone.

The `schedule` step turns on [auto-pull](#auto-pull).

The `cleanup` step lists files and folders that older versions left in `~`, with the
commands to remove them. It deletes nothing. The list is in `config.py`: add to it
when you remove a dotfile or a tool.

# Testing in Ubuntu

```bash
$ docker build -t ubuntu-zsh .
$ docker run -it --rm -v $(pwd):/home/ryan953/dotFiles ubuntu-zsh
```

Then in the image run:
```bash
$ ~/dotFiles/install.sh && zsh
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

`~/bin/dotfiles-pull` runs hourly and fast-forwards this repo to `main`. Then it runs
`./install.sh --update`, which is every task that needs neither sudo nor a person:
links, Homebrew formulae, new apps, Node, plugins and skills. It doesn't upgrade apps
that are installed, because they may be open. `./install.sh --list --update` shows the
tasks, and the output of the last run is in `~/.local/state/dotfiles/update.log`.

To leave a task out, give it a reason: `@task("apt", attended="needs sudo")`.

It never touches local work, and does nothing while the repo is on another branch. The prompt
shows `dotfiles` when there is something to commit, push or pull by hand.

To get a notification when it fails, put the name of an [ntfy.sh](https://ntfy.sh) topic in
`~/.config/dotfiles/ntfy-topic` on each machine, and subscribe to it in the ntfy app. Use a
long random name and don't commit it: anyone who knows it can read the topic. The same
failure is sent once, not every hour.

It runs from a LaunchAgent on macOS and a systemd user timer on Linux.
