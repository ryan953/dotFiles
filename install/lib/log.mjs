import { chalk } from 'zx'

export const heading = (text) => console.log(chalk.bold(`\n###### ${text}`))
export const info = (text) => console.log(`   --- ${text}`)
export const warn = (text) => console.log(chalk.yellow(`   --- ${text}`))
export const error = (text) => console.log(chalk.red(`   --- ${text}`))
