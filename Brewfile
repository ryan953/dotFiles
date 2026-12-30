# Trust is granted per item, never to the whole tap, so a formula added to one of
# these later stays untrusted until I say otherwise.
tap "domt4/autoupdate", trusted: { commands: ["autoupdate"] }
tap "umputun/apps", trusted: { formulae: ["revdiff"] }

# Command line tools
brew "agent-browser" # Drives Brave (see .claude/settings.json), so skip `agent-browser install`
brew "ast-grep"
brew "bat"
brew "colima"
brew "direnv"
brew "docker"
brew "docker-compose"
brew "docker-credential-helper"
brew "eza"
brew "fd"
brew "fnm" # Node versions. Homebrew also has its own node, as a dependency
brew "fx" # JSON viewer
brew "git"
brew "git-delta"
brew "gh"
brew "htop"
brew "jq" # JSON processor
brew "openssh" # Newer than the one in macOS, for post-quantum keys
brew "pam-reattach" # Touch ID for sudo inside tmux
brew "pyenv"
brew "rnr" # Rename multiple files
brew "ripgrep"
brew "the_silver_searcher"
brew "tmux"
brew "umputun/apps/revdiff"
brew "vim"

# Keep homebrew up to date
brew "terminal-notifier"

# Casks are marked greedy. Without this, any cask that sets auto_updates is 
# reported as current forever and never gets upgraded here.

# NerdFonts
cask "font-meslo-lg-nerd-font", greedy: true

# UI Programs
cask "anki", greedy: true
cask "brave-browser", greedy: true
cask "brave-browser@beta", greedy: true
cask "bitwarden", greedy: true
brew "bitwarden-cli"
cask "boop", greedy: true
cask "cyberduck", greedy: true
cask "firefox", greedy: true
cask "gcloud-cli", greedy: true
cask "obsidian", greedy: true
cask "shottr", greedy: true
cask "slack", greedy: true
cask "sonos", greedy: true
cask "spotify", greedy: true
cask "tailscale-app", greedy: true
cask "vlc", greedy: true
cask "zoom", greedy: true
