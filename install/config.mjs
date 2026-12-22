// What gets installed. How is in lib/ and tasks/. Homebrew packages stay in ../Brewfile.
//
// Renovate updates every version written as a github(), npm() or git() call with
// literal strings on one line. ../renovate.json has the patterns.
import { ARCH } from './lib/platform.mjs'
import { git, github, npm } from './lib/pins.mjs'

// Files in templates/ and generators/ that belong to one OS. The rest go everywhere.
export const only = {
  darwin: [
    '.config/alacritty/',
    '.config/ghostty/',
    '.config/revdiff/',
    '.claude/plugins/data/revdiff-revdiff/',
    '.cursor/',
    '.ssh/config.darwin',
    'Library/',
    'bin/alacritty-hints',
    'bin/check-brew-drift.sh',
    'bin/gs',
    'bin/repo-metrics-sentry-commits',
    'bin/repo-metrics-sentry-prs',
  ],
  linux: ['.config/systemd/', 'bin/inotify-consumers'],
}

export const fzf = github('junegunn/fzf', 'v0.76.0')

// Cloned into ~/.tmux. They rarely or never tag releases, so these are commits.
export const tmuxPlugins = [
  git('b0o/tmux-autoreload', 'main', 'e98aa3b74cfd5f2df2be2b5d4aa4ddcc843b2eba'),
  git('tmux-plugins/tmux-resurrect', 'master', 'cff343cf9e81983d3da0c8562b01616f12e8d548'),
  git('tmux-plugins/tmux-continuum', 'master', '0698e8f4b17d6454c71bf5212895ec055c578da0'),
  git('ryan953/tmux-onedark-theme', 'master', 'af014e79d4c93937c5cebee5a9ea99a858ebf5b0'),
  git('tmux-plugins/tmux-sensible', 'master', '25cb91f42d020f675bb0a2ce3fbd3a5d96119efa'),
  git('tmux-plugins/tmux-prefix-highlight', 'master', '06cbb4ecd3a0a918ce355c70dc56d79debd455c7'),
  git('sainnhe/tmux-fzf', 'master', 'ad64bb663096d497a8500469ecc64e9598058242'),
]

export const aptPackages = [
  'bc', // templates/.tmux/versions.sh compares versions with it
  'direnv',
  'htop',
  'jq',
  'locales',
  'ripgrep',
  'silversearcher-ag',
  'tmux',
  'unzip',
  'vim',
  'zsh',
]

// Not from apt: Debian renames bat and fd (batcat, fdfind), and older releases
// have no eza or delta. .zshrc and .gitconfig expect all four by these names.
const cpu = ARCH === 'arm64' ? 'aarch64' : 'x86_64'
const libc = ARCH === 'arm64' ? 'gnu' : 'musl' // musl runs on any glibc, but isn't built for every arm64 tool
const target = `${cpu}-unknown-linux-${libc}`

// {tag} in an archive name is filled in from the pin.
export const linuxBinaries = [
  { bin: 'bat', pin: github('sharkdp/bat', 'v0.27.0'), archive: `bat-{tag}-${target}` },
  { bin: 'fd', pin: github('sharkdp/fd', 'v10.5.2'), archive: `fd-{tag}-${target}` },
  { bin: 'eza', pin: github('eza-community/eza', 'v0.23.5'), archive: `eza_${target}` },
  { bin: 'delta', pin: github('dandavison/delta', '0.25.0'), archive: `delta-{tag}-${target}` },
]

export const repoMetrics = {
  bin: 'repo-metrics',
  pin: github('ryan953/repo-metrics', 'v0.2.0'),
  archive: 'repo-metrics-{tag}-aarch64-apple-darwin',
}

export const alacritty = github('alacritty/alacritty', 'v0.16.1')

export const ghExtensions = [github('seachicken/gh-poi', 'v0.18.8'), github('github/gh-stack', 'v0.3.0')]

export const playwright = npm('@playwright/cli', '0.1.27')
export const dotagents = npm('@sentry/dotagents', '3.5.0')

// The marketplace has no versions to pin.
export const claudePlugins = ['code-review', 'playground', 'pr-review-toolkit', 'skill-creator', 'typescript-lsp']
