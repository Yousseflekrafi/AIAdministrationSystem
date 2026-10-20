import { useQueryClient } from '@tanstack/react-query'
import { Clock } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { idleSeconds, markActive, startActivityTracking } from '@/lib/activity'
import { api, refreshSession } from '@/lib/api'
import { useAuthStore } from '@/stores/auth-store'

const WARN_BEFORE_SECONDS = 60

/**
 * Signs the person out after the inactivity limit announced by the server, with a
 * one-minute warning. The server enforces the same limit on token refresh.
 */
export function IdleWatcher() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const limit = useAuthStore((s) => s.idleTimeoutSeconds)
  const [remaining, setRemaining] = useState<number | null>(null)

  useEffect(() => {
    startActivityTracking()
  }, [])

  useEffect(() => {
    if (!limit) return
    let ended = false
    const tick = () => {
      const left = limit - (idleSeconds() ?? 0)
      if (left <= 0 && !ended) {
        ended = true
        // Revoke the session on the server, then return to the sign-in page.
        void api('/auth/logout', { method: 'POST', auth: false })
          .catch(() => undefined)
          .finally(() => {
            useAuthStore.getState().clear('idle')
            queryClient.clear()
          })
      }
      setRemaining(left <= WARN_BEFORE_SECONDS ? Math.max(0, left) : null)
    }
    tick()
    const timer = window.setInterval(tick, 1000)
    return () => window.clearInterval(timer)
  }, [limit, queryClient])

  const stay = () => {
    markActive()
    setRemaining(null)
    void refreshSession()
  }

  return (
    <Dialog open={remaining !== null} onOpenChange={(open) => !open && stay()}>
      <DialogContent className="max-w-sm" hideClose>
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Clock className="text-warning size-5" aria-hidden /> {t('idle.title')}
          </DialogTitle>
          <DialogDescription>{t('idle.description', { count: remaining ?? 0 })}</DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button
            variant="outline"
            onClick={() => {
              void api('/auth/logout', { method: 'POST', auth: false })
                .catch(() => undefined)
                .finally(() => {
                  useAuthStore.getState().clear()
                  queryClient.clear()
                })
            }}
          >
            {t('idle.signOut')}
          </Button>
          <Button onClick={stay} autoFocus>
            {t('idle.stay')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
