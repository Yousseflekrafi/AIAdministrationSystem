import { Loader2 } from 'lucide-react'
import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router'

import { useAuthStore } from '@/stores/auth-store'

function FullPageSpinner() {
  return (
    <div className="flex min-h-svh items-center justify-center">
      <Loader2 className="text-muted-foreground size-6 animate-spin" aria-label="Loading" />
    </div>
  )
}

/** Client-side guard for UX only. The API enforces authentication on every request. */
export function RequireAuth({ children }: { children: ReactNode }) {
  const status = useAuthStore((s) => s.status)
  const location = useLocation()
  if (status === 'unknown') return <FullPageSpinner />
  if (status === 'anonymous') {
    return <Navigate to="/auth/login" replace state={{ from: location.pathname }} />
  }
  return children
}

export function RedirectIfAuthenticated({ children }: { children: ReactNode }) {
  const status = useAuthStore((s) => s.status)
  if (status === 'unknown') return <FullPageSpinner />
  if (status === 'authenticated') return <Navigate to="/app" replace />
  return children
}
