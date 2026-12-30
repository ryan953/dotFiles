import type { Register } from 'claude-code'

import { registerJrRead } from './jr-read'

export const register: Register = on => registerJrRead(on)
