# What gets installed. How is in lib/ and tasks/. Homebrew packages stay in ../Brewfile.
#
# Renovate updates every version written as a github() or git() call with
# literal strings on one line. ../renovate.json has the patterns.
from lib.pins import Binary, Repo, git, github
from lib.platform import ARM

# Files in templates/ and generators/ that belong to one OS. The rest go everywhere.
ONLY = {
    "darwin": [
        ".config/alacritty/",
        ".config/ghostty/",
        ".config/revdiff/",
        ".claude/plugins/data/revdiff-revdiff/",
        "Library/",
        "bin/alacritty-hints",
        "bin/check-brew-drift.sh",
        "bin/claude-app-settings-drift",
        "bin/gs",
    ],
    "linux": [".config/systemd/", "bin/inotify-consumers"],
}

FZF = github("junegunn/fzf", "v0.77.0")

# Cloned into ~/.tmux. They rarely or never tag releases, so these are commits.
TMUX_PLUGINS = [
    git("b0o/tmux-autoreload", "main", "e98aa3b74cfd5f2df2be2b5d4aa4ddcc843b2eba"),
    git("tmux-plugins/tmux-resurrect", "master", "cff343cf9e81983d3da0c8562b01616f12e8d548"),
    git("tmux-plugins/tmux-continuum", "master", "0698e8f4b17d6454c71bf5212895ec055c578da0"),
    git("ryan953/tmux-onedark-theme", "master", "af014e79d4c93937c5cebee5a9ea99a858ebf5b0"),
    git("tmux-plugins/tmux-sensible", "master", "25cb91f42d020f675bb0a2ce3fbd3a5d96119efa"),
    git("tmux-plugins/tmux-prefix-highlight", "master", "06cbb4ecd3a0a918ce355c70dc56d79debd455c7"),
    git("sainnhe/tmux-fzf", "master", "ad64bb663096d497a8500469ecc64e9598058242"),
]

APT_PACKAGES = [
    "bc",  # templates/.tmux/versions.sh compares versions with it
    "direnv",
    "htop",
    "jq",
    "libatomic1",  # Node links to it, and bare servers lack it
    "locales",
    "ripgrep",
    "silversearcher-ag",
    "tmux",
    "unzip",
    "vim",
    "zsh",
]

# Not from apt: Debian renames bat and fd (batcat, fdfind), and older releases
# have no eza or delta. .zshrc and .gitconfig expect all four by these names.
# musl runs on any glibc, but isn't built for every arm64 tool.
target = "aarch64-unknown-linux-gnu" if ARM else "x86_64-unknown-linux-musl"

LINUX_BINARIES = [
    Binary("bat", github("sharkdp/bat", "v0.27.0"), f"bat-{{tag}}-{target}"),
    Binary("fd", github("sharkdp/fd", "v10.5.2"), f"fd-{{tag}}-{target}"),
    Binary("eza", github("eza-community/eza", "v0.23.5"), f"eza_{target}"),
    Binary("delta", github("dandavison/delta", "0.26.3"), f"delta-{{tag}}-{target}"),
]

# Node versions. On macOS it comes from the Brewfile.
FNM = github("Schniz/fnm", "v1.39.0")
FNM_ARCHIVE = "fnm-arm64.zip" if ARM else "fnm-linux.zip"

ALACRITTY = github("alacritty/alacritty", "v0.17.0")

GH_EXTENSIONS = [github("seachicken/gh-poi", "v0.18.9"), github("github/gh-stack", "v0.3.0")]

# Skills for Claude Code, Codex and OpenCode: a repo, and the folders in it
# to link. Other people's are pinned, because agents act on what they say.
SKILLS = [
    (Repo("ryan953/skills"), ["skills/*"]),  # not pinned: follows main
    (
        git("getsentry/skills", "main", "6bc9c0e69772c3511c424a063e78f396566927dd"),
        [
            "skills/agents-md",
            "skills/commit",
            "skills/iterate-pr",
            "skills/pr-writer",
            "skills/prompt-optimizer",
            "skills/skill-writer",
        ],
    ),
    (git("vercel-labs/agent-browser", "main", "4afc37cda839e2b6c6811c8967cfea98e8193492"), ["skills/agent-browser"]),
    (git("umputun/revdiff", "master", "fd113ae02ef0e448330696ff117be56f2a1065b8"), ["plugins/codex/skills/revdiff"]),
]

# Where a repo in SKILLS may already be checked out for editing, relative to ~. Its
# skills are linked from there, so an edit is live before it is pushed.
# ~/bin/dotfiles-pull keeps it up to date, and has the same path.
LOCAL_SKILLS = {"ryan953/skills": "code/skills"}

# What older versions of this repo left in ~. The cleanup step reports the ones
# that are still there, and never deletes anything. Add to these when removing
# something from templates/ or generators/, or when dropping a tool.

# Files that were linked from templates/. Only reported when the link is broken.
REMOVED_LINKS = [
    ".agents/agents.lock",
    ".agents/agents.toml",
    ".agents/skills/browser-test/SKILL.md",
    ".agents/skills/pr-explain/SKILL.md",
    ".alacritty.darwin.yml",
    ".alacritty.default.yml",
    ".alacritty.osx.yml",
    ".alacritty.yml",
    ".antigen.zsh",
    ".antigenrc",
    ".claude/RTK.md",
    ".claude/agents/.gitkeep",
    ".claude/cmd-or-prompt.sh",
    ".claude/notify.sh",
    ".claude/openrouter-key.sh",
    ".claude/settings.template.json",
    ".claude/skills/.gitkeep",
    ".config/alacritty/alacritty.default.yml",
    ".config/alacritty/main.yml",
    ".config/dex/dex.toml",
    ".ssh/config.darwin",
    ".tmux/version_2.3_up.conf",
    "bin/alacritty-hint-open",
    "bin/alacritty-hints-dex-refresh",
    "bin/brave",
    "bin/repo-metrics-sentry-commits",
    "bin/repo-metrics-sentry-prs",
    "bin/ssh-add-keys",
    "bin/ssh-create-key",
    "bin/task",
]

# Files and folders that nothing here uses any more. Reported when they exist.
REMOVED = [
    ".agents/replaced-skills",  # copies the skills task moved aside
    ".agentsview",
    ".antigen",
    ".config/alacritty/alacritty.yml",
    ".config/alacritty/hints-dex.toml",
    ".config/alacritty/hints.toml",
    ".cursor",  # held the links to hooks.json and mcp.json
    ".local/share/zinit/plugins/lukechilds---zsh-nvm",
    ".nvm",  # fnm replaced nvm and Volta
    ".volta",
    "Library/LaunchAgents/com.ryan953.alacritty-hints-dex.plist",
    "Library/LaunchAgents/com.ryan953.repo-metrics.sentry-commits.plist",
    "Library/LaunchAgents/com.ryan953.repo-metrics.sentry-prs.plist",
    "bin/exa",  # eza replaced it
    "bin/exa-linux-x86_64",
    "bin/repo-metrics",
]
