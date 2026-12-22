import fs from 'node:fs/promises'
import path from 'node:path'
import { $, tmpdir } from 'zx'
import { ask, run } from './shell.mjs'
import { listFiles, lstat } from './files.mjs'
import { releaseUrl } from './pins.mjs'
import { home } from './platform.mjs'
import * as log from './log.mjs'

/**
 * Clones a repo, or updates the clone that is already there. With a ref (a tag or
 * a commit) it ends up exactly there. The clone stays on its branch and keeps its
 * history, so the older scripts can still `git pull` it.
 */
export async function ensureRepo({ url, ref }, dest) {
  if (!(await lstat(dest))) await run`git clone --quiet --filter=blob:none ${url} ${dest}`
  else if (!ref) await run`git -C ${dest} pull --ff-only --quiet`
  if (!ref) return

  const git = (...args) => ask`git -C ${dest} ${args}`
  const head = (await git('rev-parse', 'HEAD')).stdout.trim()
  const pinned = (await git('rev-parse', '--verify', '--quiet', `${ref}^{commit}`)).stdout.trim()
  if (head === pinned) return
  if (!pinned) {
    const shallow = (await git('rev-parse', '--is-shallow-repository')).stdout.trim() === 'true'
    await run`git -C ${dest} fetch --quiet --tags ${shallow ? ['--unshallow'] : []} origin`
  }
  // --keep stops rather than discard local edits
  await run`git -C ${dest} reset --quiet --keep ${ref}`
}

/** Downloads a .tar.gz and installs the named executable out of it. */
export async function installFromTarball(url, bin, dir = home('.local/bin')) {
  const tmp = tmpdir()
  try {
    await $`curl -fsSL ${url} -o ${tmp}/archive.tar.gz`
    await $`tar -xzf ${tmp}/archive.tar.gz -C ${tmp}`
    const found = (await listFiles(tmp)).find((file) => path.basename(file) === bin)
    if (!found) throw new Error(`no ${bin} in ${url}`)
    await fs.mkdir(dir, { recursive: true })
    await $`install -m 755 ${path.join(tmp, found)} ${path.join(dir, bin)}`
  } finally {
    await fs.rm(tmp, { recursive: true, force: true })
  }
}

/** Installs a pinned release binary unless that version is already here. */
export async function ensureBinary({ bin, pin, archive }, dir = home('.local/bin')) {
  const dest = path.join(dir, bin)
  const installed = (await lstat(dest)) ? (await ask`${dest} --version`).stdout : ''
  if (installed.split(/[\s,]+/).some((word) => word.replace(/^v/, '') === pin.version)) {
    return log.info(`${bin} ${pin.version} already installed`)
  }
  await installFromTarball(releaseUrl(pin, `${archive}.tar.gz`), bin, dir)
  log.info(`Installed ${bin} ${pin.version}`)
}
