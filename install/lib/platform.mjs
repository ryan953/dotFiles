import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
export const HOME = os.homedir()

// DOTFILES_PLATFORM lets the tests walk the macOS tasks on Linux.
export const PLATFORM = process.env.DOTFILES_PLATFORM ?? process.platform // 'darwin' | 'linux'
export const ARCH = process.arch // 'arm64' | 'x64'

export const home = (...parts) => path.join(HOME, ...parts)
export const tilde = (file) => (file.startsWith(HOME + path.sep) ? '~' + file.slice(HOME.length) : file)

// Tools installed during a run land in these, and the shell that started us may
// not have them on its PATH yet. Listing them up front, before they exist, means
// no task has to care which earlier task installed what it needs.
export function extendPath() {
  const dirs = [home('bin'), home('.local/bin')]
  if (PLATFORM === 'darwin') {
    const prefix = ARCH === 'arm64' ? '/opt/homebrew' : '/usr/local'
    dirs.push(`${prefix}/bin`, `${prefix}/sbin`)
  }
  const current = process.env.PATH.split(path.delimiter)
  process.env.PATH = [...dirs.filter((dir) => !current.includes(dir)), ...current].join(path.delimiter)
}
