import os from 'node:os'
import { home } from '../lib/platform.mjs'
import { lstat } from '../lib/files.mjs'
import { ask, run, sudo } from '../lib/shell.mjs'
import { skip, task } from '../lib/task.mjs'

/** Runs ~/bin/dotfiles-pull every hour. */
export const autoPull = task('auto-pull', {
  darwin: async () => {
    const label = 'com.ryan953.dotfiles.pull'
    const domain = `gui/${process.getuid()}`
    // launchd only reads a plist when it is loaded, so reload it every time
    await ask`launchctl bootout ${domain}/${label}`
    await run`launchctl bootstrap ${domain} ${home('Library/LaunchAgents', `${label}.plist`)}`
  },
  linux: async () => {
    if (!(await lstat('/run/systemd/system'))) skip('systemd is not running')
    const user = os.userInfo().username
    // Without lingering, user timers only run while the user is logged in
    if ((await ask`loginctl show-user ${user} --property=Linger --value`).stdout.trim() !== 'yes') {
      await run`${await sudo()} loginctl enable-linger ${user}`
    }
    await run`systemctl --user daemon-reload`
    await run`systemctl --user enable --now dotfiles-pull.timer`
  },
}, { needs: ['templates', 'configs'] })
