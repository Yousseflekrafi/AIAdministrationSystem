import { useQuery } from '@tanstack/react-query'
import { Info, MessageSquare, TriangleAlert, X } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'
import { api } from '@/lib/api'
import { cn } from '@/lib/utils'

interface ActiveAlert {
  id: string
  created_at: string
  severity: 'info' | 'warning' | 'critical'
  title: string
  message: string
}

const TONE = {
  info: 'bg-primary/10',
  warning: 'bg-warning/20',
  critical: 'bg-destructive/15',
} as const

/**
 * Problem notices from AAP for this company (e.g. a database connection that stopped
 * working), until they are resolved. Hiding one only hides it in this tab.
 */
export function OrganizationAlertBanner({ organizationId }: { organizationId: string }) {
  const { t } = useTranslation()
  const [hidden, setHidden] = useState<string[]>([])
  const { data } = useQuery({
    queryKey: ['org-alerts', organizationId],
    queryFn: ({ signal }) =>
      api<ActiveAlert[]>(`/organizations/${organizationId}/alerts`, { signal }),
    refetchInterval: 60_000,
  })
  const visible = (data ?? []).filter((a) => !hidden.includes(a.id))
  if (visible.length === 0) return null
  return (
    <div role="status" aria-live="polite">
      {visible.map((a) => {
        const Icon = a.severity === 'info' ? Info : TriangleAlert
        return (
          <div
            key={a.id}
            className={cn('flex items-start gap-3 border-b px-4 py-2.5 text-sm', TONE[a.severity])}
          >
            <Icon
              className={cn(
                'mt-0.5 size-4 shrink-0',
                a.severity === 'critical' && 'text-destructive',
              )}
              aria-hidden
            />
            <div className="min-w-0 flex-1">
              <p className="font-medium">{a.title}</p>
              <p className="text-muted-foreground whitespace-pre-wrap">{a.message}</p>
            </div>
            <Button variant="ghost" size="sm" asChild>
              <Link to="/app/messages">
                <MessageSquare /> {t('orgAlerts.contactSupport')}
              </Link>
            </Button>
            <Button
              variant="ghost"
              size="icon"
              className="size-8"
              aria-label={t('orgAlerts.hide')}
              onClick={() => setHidden((h) => [...h, a.id])}
            >
              <X />
            </Button>
          </div>
        )
      })}
    </div>
  )
}
