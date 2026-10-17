import { Globe, Hash, Lightbulb, Target, User as UserIcon } from 'lucide-react'
import { useMemo } from 'react'
import { useTranslation } from 'react-i18next'

import { CopyButton } from '@/components/ui/copy-button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { ErrorMessage } from '@/components/ui/error-message'
import { Badge, Skeleton } from '@/components/ui/misc'
import { type ActivityFilters, useActivityEvents } from '@/features/data/overview-api'
import { useActiveOrganization } from '@/features/organizations/api'
import { formatDateTime } from '@/lib/format'

import { explainEvent } from './explain'
import { describeActivity, useActorLabel } from './labels'

const STATUS_TONE = { success: 'success', failure: 'destructive', denied: 'warning' } as const

/**
 * The events behind a chart point: what happened, to what, by whom, and — for problems —
 * why and what to do. The server scopes the list to the viewer's role.
 */
export function EventsDialog({
  filters,
  title,
  onClose,
}: {
  filters: ActivityFilters | null
  title: string
  onClose: () => void
}) {
  const { t } = useTranslation()
  const { organization } = useActiveOrganization()
  const { data, isLoading, error } = useActivityEvents(organization?.id, filters)
  const actor = useActorLabel()
  const events = useMemo(() => data ?? [], [data])
  const byAction = useMemo(() => {
    const groups = new Map<string, { sample: (typeof events)[number]; n: number }>()
    for (const e of events) {
      const g = groups.get(e.action)
      if (g) g.n += 1
      else groups.set(e.action, { sample: e, n: 1 })
    }
    return [...groups.entries()].sort((a, b) => b[1].n - a[1].n)
  }, [events])

  return (
    <Dialog open={filters !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[85vh] max-w-3xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>
            {t('drill.count', { count: events.length })}
            {filters?.scope === 'data' && ` · ${t('drill.dataOnly')}`}
          </DialogDescription>
        </DialogHeader>
        <ErrorMessage error={error} />
        {isLoading ? (
          <div className="space-y-2">
            {Array.from({ length: 3 }, (_, i) => (
              <Skeleton key={i} className="h-16" />
            ))}
          </div>
        ) : events.length === 0 ? (
          <p className="text-muted-foreground py-6 text-center text-sm">{t('drill.none')}</p>
        ) : (
          <>
            {byAction.length > 1 && (
              <div className="flex flex-wrap gap-1.5">
                {byAction.map(([action, { sample, n }]) => (
                  <Badge key={action} className="font-normal">
                    {describeActivity({ ...sample, record_id: null, resource_label: null }, t)} ·{' '}
                    {n}
                  </Badge>
                ))}
              </div>
            )}
            <ul className="divide-y rounded-lg border">
              {events.map((e) => {
                const why = explainEvent(t, e)
                const target = e.target_label ?? e.resource_label
                return (
                  <li key={e.id} className="space-y-1.5 p-3 text-sm">
                    <p className="flex flex-wrap items-center gap-2">
                      <Badge tone={STATUS_TONE[e.status]}>{t(`audit.statuses.${e.status}`)}</Badge>
                      <span className="font-medium">
                        {describeActivity({ ...e, resource_label: target }, t)}
                      </span>
                      <span className="text-muted-foreground ms-auto text-xs">
                        {formatDateTime(e.at)}
                      </span>
                    </p>
                    {why && (
                      <div className="bg-muted/60 space-y-1 rounded-md px-3 py-2">
                        <p>{why.what}</p>
                        {why.fix && (
                          <p className="text-muted-foreground flex gap-1.5 text-xs">
                            <Lightbulb className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                            {why.fix}
                          </p>
                        )}
                      </div>
                    )}
                    <p className="text-muted-foreground flex flex-wrap items-center gap-x-4 gap-y-1 text-xs">
                      <span className="flex items-center gap-1">
                        <UserIcon className="size-3.5" aria-hidden /> {actor(e)}
                      </span>
                      {target && (
                        <span className="flex items-center gap-1">
                          <Target className="size-3.5" aria-hidden /> {target}
                        </span>
                      )}
                      {e.ip_address && (
                        <span className="flex items-center gap-1">
                          <Globe className="size-3.5" aria-hidden /> {e.ip_address}
                        </span>
                      )}
                      {e.request_id && (
                        <span className="flex items-center gap-1 font-mono">
                          <Hash className="size-3.5" aria-hidden /> {e.request_id.slice(0, 12)}
                          <CopyButton
                            value={e.request_id}
                            label={t('admin.problems.copyRequest')}
                          />
                        </span>
                      )}
                    </p>
                  </li>
                )
              })}
            </ul>
          </>
        )}
      </DialogContent>
    </Dialog>
  )
}
