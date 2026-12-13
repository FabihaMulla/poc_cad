import type { Api } from './types'
import { httpApi } from './http'
import { mockApi } from './mock'

/** VITE_API_MODE=mock (default) | real. Same interface either way, so screens never know which is used. */
export const API_MODE: 'mock' | 'real' = import.meta.env.VITE_API_MODE === 'real' ? 'real' : 'mock'
export const api: Api = API_MODE === 'real' ? httpApi : mockApi
export { ApiError } from './types'
export type { Api } from './types'
