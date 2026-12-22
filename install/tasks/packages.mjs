import fs from 'node:fs/promises'
import { tmpdir } from 'zx'
import * as config from '../config.mjs'
import { ensureBinary } from '../lib/fetch.mjs'
import { readIfExists } from '../lib/files.mjs'
import * as log from '../lib/log.mjs'
import { releaseUrl } from '../lib/pins.mjs'
import { ARCH, ROOT, home } from '../lib/platform.mjs'
import { ask, has, run, sudo } from '../lib/shell.mjs'
import { skip, task } from '../lib/task.mjs'

/* Linux */

export const apt = task('apt', {
  linux: async () => {
    if (!(await has('apt-get'))) throw new Error(`only apt is supported. Install these yourself: ${config.aptPackages.join(' ')}`)
    const { stdout } = await ask`dpkg-query -W -f ${'${db:Status-Status} ${Package}\n'} ${config.aptPackages}`
    const missing = config.aptPackages.filter((name) => !stdout.split('\n').includes(`installed ${name}`))
    if (!missing.length) skip('everything is installed')
    const root = await sudo()
    await run`${root} apt-get update`
    await run`${root} env DEBIAN_FRONTEND=noninteractive apt-get install -y ${missing}`
  },
})

export const locale = task('locale', {
  linux: async () => {
    if (/^en_US\.utf-?8$/im.test((await ask`locale -a`).stdout)) skip('en_US.UTF-8 is there')
    await run`${await sudo()} localedef -i en_US -f UTF-8 en_US.UTF-8`
  },
}, { needs: ['apt'] })

export const binaries = task('binaries', {
  linux: async () => {
    const failures = []
    for (const binary of config.linuxBinaries) {
      await ensureBinary(binary).catch((err) => {
        log.error(`${binary.bin}: ${err.stderr?.trim() || err.message}`)
        failures.push(binary.bin)
      })
    }
    if (failures.length) throw new Error(`could not install ${failures.join(', ')}`)
  },
})

/* macOS */

export const rosetta = task('rosetta', {
  darwin: async () => {
    if (ARCH !== 'arm64') skip('not needed on Intel')
    if ((await ask`arch -x86_64 /usr/bin/true`).exitCode === 0) skip('already installed')
    await run`softwareupdate --install-rosetta --agree-to-license`
  },
})

export const homebrew = task('homebrew', {
  darwin: async () => {
    if (await has('brew')) skip('already installed')
    await run`/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"`
  },
})

// Every `brew` run resets the sudo timestamp, so each cask that needs root
// prompts again. Touch ID turns those prompts into a touch without storing the
// password anywhere. pam_reattach makes Touch ID work inside tmux, and
// ignore_ssh falls back to the password over SSH.
export const touchId = task('touch-id', {
  darwin: async () => {
    const file = '/etc/pam.d/sudo_local'
    const reattach = `${(await ask`brew --prefix`).stdout.trim()}/lib/pam/pam_reattach.so`
    const wanted = `auth       optional       ${reattach} ignore_ssh\nauth       sufficient     pam_tid.so\n`
    const current = await readIfExists(file)
    if (current?.toString() === wanted) skip('already enabled')

    await run`brew install pam-reattach`
    // A PAM line naming a missing library would be worse than no Touch ID.
    await fs.access(reattach)
    if (current) await run`sudo cp ${file} ${file}.bak`
    await run`printf %s ${wanted} | sudo tee ${file} > /dev/null`
    await run`sudo chmod 444 ${file}`
  },
}, { needs: ['homebrew'] })

export const brewBundle = task('brew-bundle', {
  darwin: async () => {
    await run`brew bundle --file ${ROOT}/Brewfile`
  },
}, { needs: ['homebrew'] })

export const brewAutoupdate = task('brew-autoupdate', {
  darwin: async () => {
    if (/installed and running/i.test((await ask`brew autoupdate status`).stdout)) skip('already running')
    await run`brew autoupdate start`
  },
}, { needs: ['brew-bundle'] })

export const brewDrift = task('brew-drift', {
  darwin: async () => {
    await run`${ROOT}/templates/bin/check-brew-drift.sh`
  },
}, { needs: ['homebrew'] })

export const dockerCompose = task('docker-compose', {
  darwin: async () => {
    const prefix = (await ask`brew --prefix`).stdout.trim()
    await run`mkdir -p ${home('.docker/cli-plugins')}`
    await run`ln -sfn ${prefix}/opt/docker-compose/bin/docker-compose ${home('.docker/cli-plugins/docker-compose')}`
  },
}, { needs: ['brew-bundle'] })

export const alacritty = task('alacritty', {
  darwin: async () => {
    const app = '/Applications/Alacritty.app'
    const { version } = config.alacritty
    if ((await ask`defaults read ${app}/Contents/Info CFBundleShortVersionString`).stdout.trim() === version) {
      skip(`${version} is installed`)
    }
    const tmp = tmpdir()
    const mount = `${tmp}/mount`
    try {
      await run`curl -fsSL ${releaseUrl(config.alacritty, 'Alacritty-{tag}.dmg')} -o ${tmp}/Alacritty.dmg`
      await run`hdiutil attach -quiet -nobrowse -mountpoint ${mount} ${tmp}/Alacritty.dmg`
      try {
        await run`rsync -a --delete ${mount}/Alacritty.app/ ${app}/`
      } finally {
        await run`hdiutil detach -quiet ${mount}`
      }
    } finally {
      await fs.rm(tmp, { recursive: true, force: true })
    }
  },
})

export const ghExtensionsTask = task('gh-extensions', {
  darwin: async () => {
    const installed = (await ask`gh extension list`).stdout.split('\n').map((line) => line.split('\t'))
    for (const { repo, name, tag } of config.ghExtensions) {
      const current = installed.find((columns) => columns[1] === repo)?.[2]
      if (current === tag) {
        log.info(`${name} ${tag} already installed`)
        continue
      }
      // gh won't upgrade a pinned extension, so moving the pin means reinstalling it
      if (current) await run`gh extension remove ${name}`
      await run`gh extension install ${repo} --pin ${tag}`
    }
  },
}, { needs: ['brew-bundle'] })

export const repoMetrics = task('repo-metrics', {
  darwin: async () => {
    if (ARCH !== 'arm64') skip('no release build for Intel')
    await ensureBinary(config.repoMetrics, home('bin'))
  },
})
