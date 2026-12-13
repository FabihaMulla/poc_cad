import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { api, ApiError } from '../api'
import type { Role, User } from '../types/api'

interface Session {
  user: User | null
  ready: boolean
  login(email: string, password: string): Promise<void>
  logout(): Promise<void>
  /** Demo role switcher (prototype header select). Null when VITE_DEMO_ROLE_SWITCHER=false. */
  switchRole: ((r: Role) => Promise<void>) | null
}
const Ctx = createContext<Session>(null as unknown as Session)
export const useSession = () => useContext(Ctx)
export const DEMO_SWITCHER = import.meta.env.VITE_DEMO_ROLE_SWITCHER !== 'false'

export function SessionProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [ready, setReady] = useState(false)
  useEffect(() => {
    api.me().then(setUser).catch(e => { if (!(e instanceof ApiError && e.status === 401)) console.error(e) }).finally(() => setReady(true))
  }, [])
  const login = useCallback(async (email: string, password: string) => setUser(await api.login(email, password)), [])
  const logout = useCallback(async () => { await api.logout(); setUser(null) }, [])
  const switchRole = useCallback(async (r: Role) => {
    // Real backend has no role switch: in real mode the switcher only changes the menu locally.
    if (api.demoSetRole) setUser(await api.demoSetRole(r))
    else setUser(u => (u ? { ...u, role: r } : u))
  }, [])
  return <Ctx.Provider value={{ user, ready, login, logout, switchRole: DEMO_SWITCHER ? switchRole : null }}>{children}</Ctx.Provider>
}

export function initials(name: string) {
  return name.split(/\s+/).map(p => p[0]).join('').replace(/[^A-Za-z]/g, '').slice(0, 2).toUpperCase() || '?'
}
