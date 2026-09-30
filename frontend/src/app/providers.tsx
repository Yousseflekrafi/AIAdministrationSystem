import { QueryClientProvider } from '@tanstack/react-query'
import { type ReactNode, useEffect, useState } from 'react'
import { Toaster } from 'sonner'

import { ThemeEffect } from '@/components/layout/theme-effect'
import { refreshSession } from '@/lib/api'
import { createQueryClient } from '@/lib/query-client'
import { useUiStore } from '@/stores/ui-store'

/** Restores the session from the HttpOnly refresh cookie on page load. */
function SessionBootstrap() {
  useEffect(() => {
    void refreshSession()
  }, [])
  return null
}

export function Providers({ children }: { children: ReactNode }) {
  const [queryClient] = useState(createQueryClient)
  const theme = useUiStore((s) => s.theme)
  return (
    <QueryClientProvider client={queryClient}>
      <ThemeEffect />
      <SessionBootstrap />
      {children}
      <Toaster theme={theme} position="bottom-right" richColors closeButton />
    </QueryClientProvider>
  )
}
