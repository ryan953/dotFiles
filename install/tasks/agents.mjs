import * as config from '../config.mjs'
import { run } from '../lib/shell.mjs'
import { task } from '../lib/task.mjs'

export const playwright = task('playwright', {
  darwin: async () => {
    await run`npm install -g ${config.playwright}`
  },
}, { needs: ['brew-bundle'] })

export const dotagents = task('dotagents', {
  darwin: async () => {
    await run`npx --yes ${config.dotagents} --user install`
  },
}, { needs: ['brew-bundle'] })

export const claude = task('claude', {
  darwin: async () => {
    await run`curl -fsSL https://claude.ai/install.sh | bash`
  },
})

export const claudePluginsTask = task('claude-plugins', {
  darwin: async () => {
    await run`claude plugin marketplace add anthropics/claude-plugins-official`
    for (const name of config.claudePlugins) await run`claude plugin install ${name}@claude-plugins-official`
  },
}, { needs: ['claude'] })
