# What gets installed. How is in lib/ and tasks/. Homebrew packages stay in ../Brewfile.
#
# Renovate updates every version written as a github(), npm() or git() call with
# literal strings on one line. ../renovate.json has the patterns.
from lib.pins import Binary, git, github, npm
from lib.platform import ARM

# Files in templates/ and generators/ that belong to one OS. The rest go everywhere.
ONLY = {
    "darwin": [
        ".config/alacritty/",
        ".config/ghostty/",
        ".config/revdiff/",
        ".claude/plugins/data/revdiff-revdiff/",
        ".cursor/",
        ".ssh/config.darwin",
        "Library/",
        "bin/alacritty-hints",
        "bin/check-brew-drift.sh",
        "bin/gs",
        "bin/repo-metrics-sentry-commits",
        "bin/repo-metrics-sentry-prs",
    ],
    "linux": [".config/systemd/", "bin/inotify-consumers"],
}

FZF = github("junegunn/fzf", "v0.76.0")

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
    Binary("delta", github("dandavison/delta", "0.25.0"), f"delta-{{tag}}-{target}"),
]

REPO_METRICS = Binary("repo-metrics", github("ryan953/repo-metrics", "v0.2.0"), "repo-metrics-{tag}-aarch64-apple-darwin")

ALACRITTY = github("alacritty/alacritty", "v0.16.1")

GH_EXTENSIONS = [github("seachicken/gh-poi", "v0.18.8"), github("github/gh-stack", "v0.3.0")]

PLAYWRIGHT = npm("@playwright/cli", "0.1.27")
DOTAGENTS = npm("@sentry/dotagents", "3.5.0")

# The marketplace has no versions to pin.
CLAUDE_PLUGINS = ["code-review", "playground", "pr-review-toolkit", "skill-creator", "typescript-lsp"]
