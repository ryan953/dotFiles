import { $, which } from 'zx'

// Do something: output goes to the terminal and prompts work.
export const run = $({ stdio: 'inherit' })
// Ask something: output is captured, and a failure is left to the caller.
export const ask = $({ quiet: true, nothrow: true })

export const has = async (command) => Boolean(await which(command, { nothrow: true }))

// Use as: run`${await sudo()} apt-get update`. Empty when already root.
export async function sudo() {
  if (process.getuid() === 0) return []
  if (await has('sudo')) return ['sudo']
  throw new Error('needs root, and sudo is not installed')
}
