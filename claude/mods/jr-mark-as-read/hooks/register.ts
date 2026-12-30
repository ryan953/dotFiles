import type { Register } from 'claude-code'

import { registerJrMarkAsRead } from './jr-mark-as-read'

export const register: Register = on => registerJrMarkAsRead(on)
