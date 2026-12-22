import fs from 'node:fs/promises'
import os from 'node:os'
import { which } from 'zx'
import { HOME, ROOT } from '../lib/platform.mjs'
import { ask, run } from '../lib/shell.mjs'
import { skip, task } from '../lib/task.mjs'

export const defaultShell = task('default-shell', {
  darwin: async () => {
    const zsh = await which('zsh')
    const current = (await ask`dscl . -read ${HOME} UserShell`).stdout.replace('UserShell:', '').trim()
    if (current === zsh) skip(`already ${zsh}`)
    const shells = (await fs.readFile('/etc/shells', 'utf8')).split('\n')
    if (!shells.includes(zsh)) await run`echo ${zsh} | sudo tee -a /etc/shells > /dev/null`
    // chsh asks for the password itself; through sudo it can use Touch ID
    await run`sudo chsh -s ${zsh} ${os.userInfo().username}`
  },
}, { needs: ['brew-bundle'] })

export const systemDefaults = task('defaults', {
  darwin: async () => {
    // Its last command is a killall, so its exit code says nothing.
    await run`${ROOT}/install-osx.sh || true`
  },
})
