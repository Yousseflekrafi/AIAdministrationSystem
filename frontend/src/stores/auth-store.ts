import { create } from 'zustand'

import type { User } from '@/lib/types'

type AuthStatus = 'unknown' | 'authenticated' | 'anonymous'
/** Why the last session ended, to explain it on the sign-in page. */
export type SignOutReason = 'idle' | null

interface AuthState {
  status: AuthStatus
  // The access token lives in memory only. The refresh token is an HttpOnly
  // cookie the browser manages; JavaScript never sees it.
  accessToken: string | null
  user: User | null
  /** Inactivity limit announced by the server (0 = none). */
  idleTimeoutSeconds: number
  signOutReason: SignOutReason
  setSession: (accessToken: string, user: User, idleTimeoutSeconds?: number) => void
  setUser: (user: User) => void
  clear: (reason?: SignOutReason) => void
}

export const useAuthStore = create<AuthState>()((set) => ({
  status: 'unknown',
  accessToken: null,
  user: null,
  idleTimeoutSeconds: 0,
  signOutReason: null,
  setSession: (accessToken, user, idleTimeoutSeconds = 0) =>
    set({ status: 'authenticated', accessToken, user, idleTimeoutSeconds, signOutReason: null }),
  setUser: (user) => set({ user }),
  clear: (reason = null) =>
    set({ status: 'anonymous', accessToken: null, user: null, signOutReason: reason }),
}))
