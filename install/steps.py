# The whole install, in order. Link comes first because it needs no network,
# no sudo and no packages, so nothing later can keep the configs from landing.
from lib.task import step
from tasks import agents, cleanup, dotfiles, macos, packages, plugins, schedule

STEPS = [
    step("link", "Symlink templates/ into ~", [dotfiles.link_templates]),
    step("packages", "Homebrew, or apt and release binaries", [
        packages.apt,
        packages.locale,
        packages.binaries,
        packages.fnm,
        packages.node_linux,
        packages.rosetta,
        packages.homebrew,
        packages.touch_id,
        packages.brew_bundle,
        packages.node_darwin,
        packages.brew_autoupdate,
        packages.brew_drift,
        packages.docker_compose,
        packages.alacritty,
        packages.gh_extensions,
        packages.repo_metrics,
    ]),
    # After packages: the Linear hints need jq and the linear CLI.
    step("generate", "Write the configs that generators/ print", [dotfiles.host_profile, dotfiles.generate_configs]),
    step("plugins", "Install or update fzf, tmux and vim plugins", [plugins.fzf, plugins.tmux, plugins.vim, plugins.z]),
    step("macos", "Default shell and system preferences", [macos.default_shell, macos.system_defaults]),
    step("agents", "Skills, Claude Code and its plugins", [
        agents.skills,
        agents.claude,
        agents.claude_plugins,
    ]),
    step("cleanup", "List what older versions left behind, without deleting it", [cleanup.leftovers]),
    # Last: it can start pulling right away, which shouldn't happen mid-install.
    step("schedule", "Pull this repo every hour", [schedule.launchd, schedule.systemd]),
]
STEPS = [s for s in STEPS if s.tasks]  # drops whole steps the OS has no tasks for
