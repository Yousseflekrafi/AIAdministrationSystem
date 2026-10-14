import { useTranslation } from 'react-i18next'

import type { ConnectionStatus } from '@/lib/types'
import { cn } from '@/lib/utils'

const TONES: Record<ConnectionStatus, string> = {
  healthy: 'bg-success',
  untested: 'bg-muted-foreground',
  unreachable: 'bg-destructive',
  auth_failed: 'bg-destructive',
  error: 'bg-destructive',
}

export function ConnectionStatusBadge({ status }: { status: ConnectionStatus }) {
  const { t } = useTranslation()
  return (
    <span className="inline-flex items-center gap-1.5 text-xs font-medium whitespace-nowrap">
      <span className={cn('size-2 rounded-full', TONES[status])} aria-hidden />
      {t(`connectionStatus.${status}`)}
    </span>
  )
}

export function ServiceStatus({ value }: { value: string }) {
  const { t } = useTranslation()
  const ok = value === 'ok'
  return (
    <span className="inline-flex items-center gap-1.5 text-sm">
      <span
        className={cn('size-2 rounded-full', ok ? 'bg-success' : 'bg-destructive')}
        aria-hidden
      />
      {t(ok ? 'admin.serviceStatus.ok' : 'admin.serviceStatus.unavailable')}
    </span>
  )
}
