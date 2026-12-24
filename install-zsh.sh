#!/usr/bin/env bash
set -euo pipefail
IFS=$'\n\t'

cd "$(dirname "$0")"

backup_file () {
  local file="$1"
  # regular file and not a symlink
  # https://tldp.org/LDP/abs/html/fto.html
  if [ -f "$file" ] && [ ! -h "$file" ]; then
    mv "$file" "$file.bak"
    echo "   --- Backed up: $file"
  fi
}

link_file () {
  local source="$1"
  local dest="$2"
  mkdir -p "$(dirname "$dest")"
  ln -sf "$source" "$dest"
  echo "   --- Linked: $source to $dest"
}

copy_file () {
  local source="$1"
  local dest="$2"
  mkdir -p "$(dirname "$dest")"
  cp -f "$source" "$dest"
  echo "   --- Copied: $source to $dest"
}

ensure_repo () {
  local name="$1"
  local repo="$2"
  local dest="$3"
  if [ -d "$dest" ]; then
    echo "###### Updating $name"
    git -C "$dest" pull
  else
    echo "###### Cloning $name"
    git clone --depth 1 "$repo" "$dest"
  fi
}

ensure_font () {
  local release=$1
  local name=$2

  wget \
    --output-document "/tmp/${name}.zip" \
    "https://github.com/ryanoasis/nerd-fonts/releases/download/${release}/${name}.zip"
  unzip -o "/tmp/${name}.zip" -d ~/.local/share/fonts
}

sudo_cmd () {
  if [ "$(id -u)" = "0" ]; then
    echo ''
  elif command -v sudo; then
    echo 'sudo'
  fi
}

# Every `brew` run resets the sudo timestamp, so each cask that needs root
# prompts again. Touch ID turns those prompts into a touch without storing the
# password anywhere. pam_reattach makes Touch ID work inside tmux, and
# ignore_ssh falls back to the password over SSH.
enable_touch_id_sudo () {
  local reattach sudo_local
  reattach="$(brew --prefix)/lib/pam/pam_reattach.so"
  sudo_local="auth       optional       $reattach ignore_ssh
auth       sufficient     pam_tid.so"

  if [ "$(cat /etc/pam.d/sudo_local 2> /dev/null)" = "$sudo_local" ]; then
    return
  fi

  echo "###### Enabling Touch ID for sudo"
  brew install pam-reattach
  if [ ! -f "$reattach" ]; then
    echo "   --- $reattach not found; skipping Touch ID for sudo"
    return
  fi
  if [ -f /etc/pam.d/sudo_local ]; then
    sudo cp /etc/pam.d/sudo_local /etc/pam.d/sudo_local.bak
    echo "   --- Backed up: /etc/pam.d/sudo_local"
  fi
  printf '%s\n' "$sudo_local" | sudo tee /etc/pam.d/sudo_local > /dev/null
  sudo chmod 444 /etc/pam.d/sudo_local
}

install_dpkg () {
  local url="${1}"
  local filename
  filename=$(basename "$url")
  local Sudo
  Sudo=$(sudo_cmd)

  (cd /tmp && curl -LO "$url")
  $Sudo dpkg -i "/tmp/${filename}"
}

install_repo_metrics () {
  # Download + extract the latest repo-metrics release binary into ~/bin.
  # $1 is the release target triple, e.g. x86_64-unknown-linux-gnu.
  local target="$1"

  # Resolve the download URL for this target directly from the latest release,
  # so we skip cleanly when a release has no matching binary attached.
  local url
  url=$(curl -sL https://api.github.com/repos/ryan953/repo-metrics/releases/latest \
    | grep '"browser_download_url":' \
    | grep "$target" \
    | head -n1 \
    | sed -E 's/.*"(https[^"]+)".*/\1/')
  if [ -z "$url" ]; then
    echo "   --- No repo-metrics release asset for ${target}; skipping"
    return 0
  fi

  local archive
  archive=$(basename "$url")
  echo "###### Installing repo-metrics (${archive})"
  mkdir -p ~/bin
  (
    cd /tmp \
    && curl -fLO "$url" \
    && tar -xzf "$archive" -C ~/bin
  ) || echo "   --- Failed to install repo-metrics; skipping"
}

# Claude Code, its plugins and skills. Plugins come from the generated
# settings, so each host installs only what its profile enables.
install_claude () {
  if ! command -v claude > /dev/null; then
    curl -fsSL https://claude.ai/install.sh | bash
    export PATH="$HOME/.local/bin:$PATH"
  fi

  echo "###### Installing Claude plugins"
  python3 - "$HOME/.claude/settings.json" <<'PY' | while IFS=$'\t' read -r kind value; do
import json, sys
settings = json.load(open(sys.argv[1]))
for market in settings.get("extraKnownMarketplaces", {}).values():
    source = market["source"]
    print("marketplace\t" + (source.get("repo") or source.get("path")))
for plugin, enabled in settings.get("enabledPlugins", {}).items():
    if enabled:
        print("plugin\t" + plugin)
PY
    case "$kind" in
      marketplace) claude plugin marketplace add "${value/#\~/$HOME}" || true ;;
      plugin) claude plugin install "$value" || true ;;
    esac
  done

  echo "###### Installing skills with dotagents"
  if [ -d "$HOME/code/skills/skills" ]; then
    mkdir -p "$HOME/.agents/sources"
    ln -sfn "$HOME/code/skills" "$HOME/.agents/sources/skills"
  fi
  # The lock was linked into this repo before. It is per host now.
  if [ -L "$HOME/.agents/agents.lock" ]; then
    rm "$HOME/.agents/agents.lock"
  fi
  if command -v npx > /dev/null; then
    npx -y @sentry/dotagents --user install
  else
    echo "   --- npx not found. Install Node, then run: npx @sentry/dotagents --user install"
  fi
}

install_fnm_linux () {
  local version="v1.39.0"
  local archive
  case "$(uname -m)" in
    x86_64) archive="fnm-linux.zip" ;;
    aarch64) archive="fnm-arm64.zip" ;;
    *)
      echo "   --- No fnm release build for $(uname -m) Linux; skipping"
      return
    ;;
  esac

  curl -fL -o "/tmp/$archive" "https://github.com/Schniz/fnm/releases/download/${version}/${archive}"
  unzip -o "/tmp/$archive" -d ~/bin
  chmod +x ~/bin/fnm
  rm "/tmp/$archive"
}

# Install the latest stable Node, make it the default, and use it in this script.
install_node () {
  export PATH="$HOME/bin:$PATH"
  if ! command -v fnm > /dev/null; then
    echo "   --- fnm not found; skipping Node"
    return
  fi

  eval "$(fnm env --shell bash)"

  # Not `fnm install --latest`, which also picks alpha releases
  local version
  version="$(fnm ls-remote | awk '$1 ~ /^v[0-9]+\.[0-9]+\.[0-9]+$/ { latest = $1 } END { print latest }')"
  fnm install "$version"
  fnm default "$version"
  fnm use "$version"
}

file_exists_indicator () {
  file="${1:-}"

  if [[ -f "$file" ]]; then
    printf "\033[1;32m✔\033[0m"
  else
    printf "\033[1;31m✘\033[0m"
  fi
}

init () {
  OS="$(uname)"
  case $OS in
    Darwin)
      arch_name="$(uname -m)"
      if [ "$arch_name" = "x86_64" ]; then
        if [ "$(sysctl -in sysctl.proc_translated)" = "1" ]; then
          echo "ERROR: Running on Rosetta 2"
          echo ""
          echo "Re-run this as:"
          echo "   arch -arm64 $0"
          echo ""
          exit 1
        else
          echo "Running on native Intel"
        fi
      elif [ "$arch_name" = "arm64" ]; then
        echo "Running on ARM"
      else
        echo "Unknown architecture: ${arch_name}"
      fi

      echo "##### Install Apple Command Line Tools"
      xcode-select --install || true

      if [[ -f /usr/local/bin/brew ]]; then
        eval "$(/usr/local/bin/brew shellenv)"
      fi
      if [[ -f /opt/homebrew/bin/brew ]]; then
        eval "$(/opt/homebrew/bin/brew shellenv)"
      fi

      enable_touch_id_sudo

      echo "###### Installing OSX Dependencies"
      brew bundle

      # Keep homebrew up to date
      brew autoupdate --start || true

      mkdir -p ~/.docker/cli-plugins
      ln -sfn $(brew --prefix)/opt/docker-compose/bin/docker-compose ~/.docker/cli-plugins/docker-compose

      ./templates/bin/check-brew-drift.sh

      echo "###### Installing Alacritty"
      ALACRITTY_VERSION="v0.16.1"
      curl -LO https://github.com/alacritty/alacritty/releases/download/${ALACRITTY_VERSION}/Alacritty-${ALACRITTY_VERSION}.dmg
      hdiutil attach Alacritty-${ALACRITTY_VERSION}.dmg
      cp -r /Volumes/Alacritty/Alacritty.app /Applications/Alacritty.app
      hdiutil detach /Volumes/Alacritty
      rm Alacritty-${ALACRITTY_VERSION}.dmg

      gh extension install seachicken/gh-poi
      gh extension install github/gh-stack
      gh extension upgrade --all

      if [ "$arch_name" = "arm64" ]; then
        install_repo_metrics aarch64-apple-darwin
      else
        echo "   --- No repo-metrics release build for ${arch_name} macOS; skipping"
      fi

      # OSX Settings
      ./install-osx.sh
    ;;
    Linux)
      echo "###### Installing Linux Dependencies"
      local Sudo
      Sudo=$(sudo_cmd)

      arch_name="$(uname -m)"
      if [ "$arch_name" = "x86_64" ]; then
        echo "Running on x86"
        install_dpkg https://github.com/sharkdp/bat/releases/download/v0.24.0/bat_0.24.0_amd64.deb

        # libgcc-s1 >= 4.2 is needed for delta on 18.04
        $Sudo apt-get install -y libgcc-s1
        install_dpkg https://github.com/dandavison/delta/releases/download/0.17.0/git-delta_0.17.0_amd64.deb

        install_dpkg https://github.com/sharkdp/fd/releases/download/v9.0.0/fd_9.0.0_amd64.deb

        install_dpkg https://github.com/BurntSushi/ripgrep/releases/download/14.1.0/ripgrep_14.1.0-1_amd64.deb

      elif [ "$arch_name" = "aarch64" ]; then
        echo "Running on ARM"

        install_dpkg https://github.com/sharkdp/bat/releases/download/v0.24.0/bat_0.24.0_arm64.deb

        # libgcc-s1 >= 4.2 is needed for delta on 18.04
        $Sudo apt-get install -y libgcc-s1
        install_dpkg https://github.com/dandavison/delta/releases/download/0.17.0/git-delta_0.17.0_arm64.deb

        install_dpkg https://github.com/sharkdp/fd/releases/download/v9.0.0/fd_9.0.0_arm64.deb

      else
        echo "Unknown architecture: ${arch_name}"
      fi
      
      $Sudo apt-get install -y \
        bat \
        direnv \
        fd \
        git \
        htop \
        jq \
        libatomic1 \
        ripgrep \
        silversearcher-ag \
        unzip \
        vim

      mkdir -p ~/bin

      install_fnm_linux

      if dpkg --compare-versions "$(lsb_release -sr)" 'le' '18.04' ; then
        filename=tmux-3.0a-x86_64.AppImage
        if [ -f $filename ]; then
          (
            cd ~/bin \
            && curl -LO https://github.com/nelsonenzo/tmux-appimage/releases/download/3.0a-appimage0.2.0/tmux-3.0a-x86_64.AppImage
          )
        fi
        ln -sf ~/bin/$filename ~/bin/tmux
      else
        $Sudo apt-get install -y tmux
      fi

      (
        cd /tmp \
        && curl -LO https://github.com/ogham/exa/releases/download/v0.10.1/exa-linux-x86_64-v0.10.1.zip \
        && unzip -o exa-linux-x86_64-v0.10.1.zip -d ~/bin
      )
      ln -sf ~/bin/exa-linux-x86_64 ~/bin/exa

      if [ "$arch_name" = "x86_64" ]; then
        install_repo_metrics x86_64-unknown-linux-gnu
      else
        echo "   --- No repo-metrics release build for ${arch_name} Linux; skipping"
      fi

      # NerdFonts
      echo "### Download fonts"
      # ensure_font "v2.1.0" "Meslo"
      if command -v fc-cache > /dev/null; then
        fc-cache -fv
      fi
    ;;
  esac

  echo "###### Installing Node"
  install_node

  echo "###### Linking templates/ to $HOME"
  for source in $(find $(pwd)/templates -type f | sort -nr); do
    dest="${source//$(pwd)\/templates/$HOME}"
    backup_file "$dest"
    link_file "$source" "$dest"
  done

  # Files which must be copied, not symlinked
  rm -f "$HOME"/.tmux/version_* || true
  copy_file "$(pwd)/templates/.tmux/version_1.9_down.conf" "$HOME/.tmux/version_1.9_down.conf"
  copy_file "$(pwd)/templates/.tmux/version_1.9_to_2.1.conf" "$HOME/.tmux/version_1.9_to_2.1.conf"
  copy_file "$(pwd)/templates/.tmux/version_2.1_up.conf" "$HOME/.tmux/version_2.1_up.conf"
  copy_file "$(pwd)/templates/.tmux/version_2.3_to_3.0.conf" "$HOME/.tmux/version_2.3_to_3.0.conf"
  copy_file "$(pwd)/templates/.tmux/version_3.5_up.conf" "$HOME/.tmux/version_3.5_up.conf"

  echo "###### Host profile: $(./templates/bin/dotfiles-profile --init)"

  echo "###### Generating config files"
  for source in $(find "$(pwd)/generators" -type f | sort -nr); do
    dest="${source//$(pwd)\/generators/$HOME}"
    mkdir -p "$(dirname "$dest")"
    backup_file "$dest"
    # A file that was linked into this repo before must not be written through.
    if [ -L "$dest" ]; then
      rm "$dest"
    fi
    eval "$source" > "$dest.tmp"
    mv "$dest.tmp" "$dest"
    echo "   --- Generated: $dest"
  done

  # Install or update fzf
  ensure_repo "fzf" https://github.com/junegunn/fzf.git ~/.fzf
  ~/.fzf/install --key-bindings --completion --no-update-rc

  ensure_repo "Tmux Autoreload" https://github.com/b0o/tmux-autoreload ~/.tmux/tmux-autoreload
  ensure_repo "Tmux Resurrect" https://github.com/tmux-plugins/tmux-resurrect ~/.tmux/tmux-resurrect
  ensure_repo "Tmux Continuum" https://github.com/tmux-plugins/tmux-continuum ~/.tmux/tmux-continuum
  ensure_repo "Tmux Theme (clone)" https://github.com/ryan953/tmux-onedark-theme.git ~/.tmux/tmux-onedark-theme
  ensure_repo "Tmux Sensible" https://github.com/tmux-plugins/tmux-sensible ~/.tmux/tmux-sensible
  ensure_repo "Tmux Prefix Highlight" https://github.com/tmux-plugins/tmux-prefix-highlight.git ~/.tmux/tmux-prefix-highlight
  ensure_repo "Tmux fzf" https://github.com/sainnhe/tmux-fzf ~/.tmux/tmux-fzf

  # Install or update vundle (depends on vim)
  ensure_repo "Vundle" https://github.com/VundleVim/Vundle.vim.git ~/.vim/bundle/Vundle.vim
  vim +PluginInstall +qall

  # File dependency for `z` Oh-My-Zsh plugin (loaded via zinit)
  touch ~/.z

  # Allow zsh, then change the default
  case $OS in
    Darwin)
      zsh_path=$(command -v zsh)
      if [[ $(dscl . -read ~/ UserShell | sed 's/UserShell: //') == $zsh_path ]]; then
        echo "Shell set to $zsh_path"
      else
        sudo sh -c "echo $zsh_path >> /etc/shells"
        # chsh asks for the password itself; through sudo it can use Touch ID
        sudo chsh -s "$zsh_path" "$USER"
      fi

      npm install -g @playwright/cli@latest

    ;;
    Linux)
    ;;
  esac

  install_claude
  echo "###### Done"

  echo ""
  echo "You can extend this setup by editing these files:"
  echo " $(file_exists_indicator "$HOME/.zprofile") ~/.zprofile then start a new zsh session"
  echo " $(file_exists_indicator "$HOME/.gitconfig.local") ~/.gitconfig.local"
  echo " $(file_exists_indicator "$HOME/.ssh/config.local") ~/.ssh/config.local"
  echo ""
  echo "Install gcloud CLI with: curl https://sdk.cloud.google.com | bash"

  echo ""
  # https://github.com/romkatv/powerlevel10k/blob/master/README.md#weird-things-happen-after-typing-source-zshrc
  echo "Start a new zsh session to load changes. (new tab, or run $(command -v zsh))"
}

init
