// The whole install, in order. Link comes first because it needs no network,
// no sudo and no packages, so nothing later can keep the configs from landing.
import * as agents from './tasks/agents.mjs'
import * as dotfiles from './tasks/dotfiles.mjs'
import * as macos from './tasks/macos.mjs'
import * as packages from './tasks/packages.mjs'
import * as plugins from './tasks/plugins.mjs'
import * as schedule from './tasks/schedule.mjs'
import { step } from './lib/task.mjs'

export const steps = [
  step('link', 'Symlink templates/ into ~', [dotfiles.linkTemplates]),

  step('packages', 'Homebrew, or apt and release binaries', [
    packages.apt,
    packages.locale,
    packages.binaries,
    packages.rosetta,
    packages.homebrew,
    packages.touchId,
    packages.brewBundle,
    packages.brewAutoupdate,
    packages.brewDrift,
    packages.dockerCompose,
    packages.alacritty,
    packages.ghExtensionsTask,
    packages.repoMetrics,
  ]),

  // After packages: the Linear hints need jq and the linear CLI.
  step('generate', 'Write the configs that generators/ print', [dotfiles.generateConfigs]),

  step('plugins', 'Install or update fzf, tmux and vim plugins', [plugins.fzf, plugins.tmux, plugins.vim, plugins.z]),

  step('macos', 'Default shell and system preferences', [macos.defaultShell, macos.systemDefaults]),

  step('agents', 'Claude Code, dotagents and Playwright', [
    agents.playwright,
    agents.dotagents,
    agents.claude,
    agents.claudePluginsTask,
  ]),

  // Last: it can start pulling right away, which shouldn't happen mid-install.
  step('schedule', 'Pull this repo every hour', [schedule.autoPull]),
].filter((s) => s.tasks.length) // drops whole steps the OS has no tasks for
