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


# Host profiles
Each host has a profile: `work`, `personal`, `srv` or `srv-claude`. `templates/bin/dotfiles-profile` prints it.
It reads `$DOTFILES_PROFILE`, then `~/.config/dotfiles/profile`, then guesses (Linux is `srv`; a Mac with `~/code/sentry` or `box` is `work`).
`srv-claude` is the container on srv that runs Claude Remote Control. The homelab repo starts it with `DOTFILES_PROFILE=srv-claude`.
To change it: `echo personal > ~/.config/dotfiles/profile`, then run `./install.sh generate agents`.

The `generate` step writes these files for the profile:
- `~/.claude/settings.json` from `claude/settings/*.json` (layers per profile are in `claude/build-settings.py`)
- `~/.claude/CLAUDE.profile.md` from `claude/profiles/`, imported by `~/.claude/CLAUDE.md`

Claude Code loads mods straight from `claude/mods/`. They are not in `templates/`, because it refuses a mod whose files are links.

The `agents` step then installs the plugins that `settings.json` turns on, and links the skills listed in `install/config.py`. Skills from `ryan953/skills` come from `~/code/skills` when it is cloned.

The Claude app also writes to `~/.claude/settings.json`. Run `claude-settings-drift` to list those writes, copy the wanted ones into a layer, and run `./install.sh generate`. The hourly update leaves the file alone while it has such writes, so a change to `claude/` waits for that too.


# Claude.app settings

The desktop app keeps its own settings and does not sync them between laptops. `claude/app-settings.json` holds the reference values. Run `claude-app-settings-drift` to list where this laptop differs. It changes nothing: fix a difference in the app's Settings, or edit the reference. This repo is public, so keep private repo names and account ids out of the reference.


# Auto-pull

`~/bin/dotfiles-pull` runs hourly and fast-forwards this repo to `main`. Then it runs
`./install.sh --update`, which is every task that needs neither sudo nor a person:
links, Homebrew formulae, new apps, Node, plugins and skills. It doesn't upgrade apps
that are installed, because they may be open. `./install.sh --list --update` shows the
tasks, and the output of the last run is in `~/.local/state/dotfiles/update.log`.

To leave a task out, give it a reason: `@task("apt", attended="needs sudo")`.

On a machine that needs only some of the tasks, name them: `dotfiles-pull link agents`.

It never touches local work, and does nothing while the repo is on another branch. The prompt
shows `dotfiles` when there is something to commit, push or pull by hand.

When `ryan953/skills` is cloned in `~/code/skills`, that is fast-forwarded first, by the same
rules. The two don't hold each other back, but either one failing to pull fails the run.

It runs from a LaunchAgent on macOS and a systemd user timer on Linux.

## Sentry

Each run checks in with [Sentry Crons](https://docs.sentry.io/product/crons/). To turn it on,
put the DSN of a Sentry project in `~/.config/dotfiles/sentry-dsn` on each machine. Don't
commit it: this repo is public, and anyone with the DSN can send check-ins. Without the file
nothing is sent.

All machines report to one monitor, `dotfiles-update`, which the first check-in creates. Each
machine is its own environment there, named after the host, with its own status and issues.
Sentry gets the host name and whether the run worked, never the output.

- **Failed:** the run shows up right away. Two failures in a row open an issue.
- **Missed:** shown after 2 days of silence, and an issue after 3, because laptops sleep.
- **On another branch:** counts as a run that worked.

The schedule is set in `dotfiles-pull` and sent with every check-in, so change it there, not in
Sentry. When you retire a machine, delete its environment from the monitor.
