import { create } from 'zustand'

import type { User } from '@/lib/types'

type AuthStatus = 'unknown' | 'authenticated' | 'anonymous'

interface AuthState {
  status: AuthStatus
  // The access token lives in memory only. The refresh token is an HttpOnly
  // cookie the browser manages; JavaScript never sees it.
  accessToken: string | null
  user: User | null
  setSession: (accessToken: string, user: User) => void
  setUser: (user: User) => void
  clear: () => void
}

export const useAuthStore = create<AuthState>()((set) => ({
  status: 'unknown',
  accessToken: null,
  user: null,
  setSession: (accessToken, user) => set({ status: 'authenticated', accessToken, user }),
  setUser: (user) => set({ user }),
  clear: () => set({ status: 'anonymous', accessToken: null, user: null }),
}))
