import fs from 'node:fs/promises'
import * as config from '../config.mjs'
import { ensureRepo } from '../lib/fetch.mjs'
import * as log from '../lib/log.mjs'
import { home } from '../lib/platform.mjs'
import { ask, run } from '../lib/shell.mjs'
import { task } from '../lib/task.mjs'

export const fzf = task('fzf', async () => {
  await ensureRepo(config.fzf, home('.fzf'))
  await run`${home('.fzf/install')} --key-bindings --completion --no-update-rc`
})

export const tmux = task('tmux', async () => {
  const failures = []
  for (const plugin of config.tmuxPlugins) {
    await ensureRepo(plugin, home('.tmux', plugin.name)).then(
      () => log.info(plugin.name),
      () => failures.push(plugin.name),
    )
  }
  if (failures.length) throw new Error(`could not fetch ${failures.join(', ')}`)
})

export const vim = task('vim', async () => {
  const bundle = home('.vim/bundle')
  // Not pinned: Vundle can't pin plugins, and it updates itself along with them.
  await ensureRepo({ url: 'https://github.com/VundleVim/Vundle.vim.git' }, `${bundle}/Vundle.vim`)
  // -es: no screen and no "press enter", which .vimrc causes the first time by
  // naming a colorscheme that isn't installed yet. Vim's exit code reports that
  // error too, so look for the plugins instead.
  await ask`vim -es -u ${home('.vimrc')} -i NONE -c PluginInstall! -c qall < /dev/null`
  const wanted = (await fs.readFile(home('.vimrc'), 'utf8')).matchAll(/^Plugin '([^']+)'/gm)
  const present = await fs.readdir(bundle)
  const missing = [...wanted].map(([, name]) => name.split('/').at(-1).replace(/\.git$/, '')).filter((n) => !present.includes(n))
  if (missing.length) throw new Error(`vim did not install ${missing.join(', ')}`)
  log.info(`${present.length} plugins in ~/.vim/bundle`)
})

// File dependency for the `z` Oh-My-Zsh plugin (loaded via zinit)
export const z = task('z', async () => {
  await run`touch ${home('.z')}`
})
