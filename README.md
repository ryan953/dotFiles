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


# Host profiles
Each host has a profile: `work`, `personal` or `srv`. `templates/bin/dotfiles-profile` prints it.
It reads `$DOTFILES_PROFILE`, then `~/.config/dotfiles/profile`, then guesses (Linux is `srv`; a Mac with `~/code/sentry` or `box` is `work`).
To change it: `echo personal > ~/.config/dotfiles/profile`, then run `install-zsh.sh`.

`install-zsh.sh` generates these files for the profile:
- `~/.claude/settings.json` from `claude/settings/*.json` (layers per profile are in `claude/build-settings.py`)
- `~/.claude/CLAUDE.profile.md` from `claude/profiles/`, imported by `~/.claude/CLAUDE.md`
- `~/.agents/agents.toml`, which installs skills from `~/code/skills` when it is cloned, else from GitHub

The Claude app also writes to `~/.claude/settings.json`. Run `claude-settings-drift` to list those writes, copy the wanted ones into a layer, and run `install-zsh.sh` again.
