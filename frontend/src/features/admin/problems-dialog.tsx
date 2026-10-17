import { Building2, Lightbulb, FolderKanban, Globe, Hash, User } from 'lucide-react'
import { useMemo } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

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
import { formatDate, formatDateTime } from '@/lib/format'

import { explainEvent } from '@/features/activity/explain'
import { activityKind } from '@/features/activity/labels'

import { type ProblemEvent, type ProblemScope, useProblemsByDay } from './api'

/** Detail values worth showing (reason, error, status, ...); nested objects are summarized. */
function detailEntries(details: Record<string, unknown>): [string, string][] {
  return Object.entries(details)
    .filter(([, v]) => v !== null && v !== undefined && v !== '')
    .slice(0, 8)
    .map(([k, v]) => [
      k,
      typeof v === 'string' || typeof v === 'number' || typeof v === 'boolean'
        ? String(v)
        : JSON.stringify(v),
    ])
}

function reasonOf(details: Record<string, unknown>): string | null {
  for (const key of ['reason', 'cause', 'status', 'error']) {
    const value = details[key]
    if (typeof value === 'string' && value) return value
  }
  return null
}

function countBy(events: ProblemEvent[], key: (e: ProblemEvent) => string) {
  const counts = new Map<string, number>()
  for (const e of events) counts.set(key(e), (counts.get(key(e)) ?? 0) + 1)
  return [...counts.entries()].sort((a, b) => b[1] - a[1])
}

/** What failed or was denied on one day: action, reason, company, user. */
export function ProblemsDialog({
  day,
  onClose,
  scope = {},
}: {
  day: string | null
  onClose: () => void
  /** Narrow to one company or user; ``includeSuccess`` lists every event of the day. */
  scope?: ProblemScope
}) {
  const { t } = useTranslation()
  const { data, isLoading, error } = useProblemsByDay(day, scope)
  const events = useMemo(() => data ?? [], [data])
  const byAction = useMemo(() => countBy(events, (e) => e.action), [events])
  const byOrg = useMemo(
    () => countBy(events, (e) => e.organization_name ?? t('admin.problems.noCompany')),
    [events, t],
  )
  return (
    <Dialog open={day !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[85vh] max-w-3xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>
            {t(scope.includeSuccess ? 'drill.eventsOn' : 'admin.problems.title', {
              date: day ? formatDate(day, { dateStyle: 'full', timeZone: 'UTC' }) : '',
            })}
          </DialogTitle>
          <DialogDescription>
            {t('admin.problems.count', { count: events.length })}
          </DialogDescription>
        </DialogHeader>
        <ErrorMessage error={error} />
        {isLoading ? (
          <div className="space-y-2">
            {Array.from({ length: 3 }, (_, i) => (
              <Skeleton key={i} className="h-20" />
            ))}
          </div>
        ) : events.length === 0 ? (
          <p className="text-muted-foreground py-6 text-center text-sm">
            {t('admin.problems.none')}
          </p>
        ) : (
          <>
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="rounded-lg border p-3">
                <p className="text-muted-foreground mb-2 text-xs">{t('admin.problems.byAction')}</p>
                <div className="flex flex-wrap gap-1.5">
                  {byAction.map(([action, n]) => (
                    <Badge key={action} className="font-normal" title={action}>
                      {activityKind(action, t)} · {n}
                    </Badge>
                  ))}
                </div>
              </div>
              <div className="rounded-lg border p-3">
                <p className="text-muted-foreground mb-2 text-xs">
                  {t('admin.problems.byCompany')}
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {byOrg.map(([org, n]) => (
                    <Badge key={org} className="font-normal">
                      {org} · {n}
                    </Badge>
                  ))}
                </div>
              </div>
            </div>
            <ul className="divide-y rounded-lg border">
              {events.map((e) => (
                <li key={e.id} className="space-y-1.5 p-3 text-sm">
                  <p className="flex flex-wrap items-center gap-2">
                    <Badge tone={e.status === 'denied' ? 'warning' : 'destructive'}>
                      {t(`audit.statuses.${e.status}`)}
                    </Badge>
                    <span className="font-mono font-medium">{e.action}</span>
                    {e.resource_type && (
                      <span className="text-muted-foreground">
                        {e.target_label ??
                          `${e.resource_type}${e.resource_id ? ` · ${e.resource_id.slice(0, 8)}…` : ''}`}
                      </span>
                    )}
                    <span className="text-muted-foreground ms-auto text-xs">
                      {formatDateTime(e.created_at)}
                    </span>
                  </p>
                  {(() => {
                    const why = explainEvent(t, { ...e, reason: reasonOf(e.details) })
                    return why ? (
                      <div className="space-y-0.5 text-sm">
                        <p>{why.what}</p>
                        {why.fix && (
                          <p className="text-muted-foreground flex gap-1.5 text-xs">
                            <Lightbulb className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                            {why.fix}
                          </p>
                        )}
                      </div>
                    ) : null
                  })()}
                  {detailEntries(e.details).length > 0 && (
                    <dl className="bg-muted/50 grid grid-cols-[max-content_1fr] gap-x-3 gap-y-0.5 rounded-md px-3 py-2 text-xs">
                      {detailEntries(e.details).map(([k, v]) => (
                        <div key={k} className="contents">
                          <dt className="text-muted-foreground">{k}</dt>
                          <dd className="break-all">{v}</dd>
                        </div>
                      ))}
                    </dl>
                  )}
                  <p className="text-muted-foreground flex flex-wrap items-center gap-x-4 gap-y-1 text-xs">
                    <span className="flex items-center gap-1">
                      <Building2 className="size-3.5" aria-hidden />
                      {e.organization_id ? (
                        <Link
                          to={`/admin/organizations/${e.organization_id}`}
                          className="text-foreground hover:underline"
                        >
                          {e.organization_name ?? e.organization_id}
                        </Link>
                      ) : (
                        t('admin.problems.noCompany')
                      )}
                    </span>
                    {e.project_name && (
                      <span className="flex items-center gap-1">
                        <FolderKanban className="size-3.5" aria-hidden /> {e.project_name}
                      </span>
                    )}
                    <span className="flex items-center gap-1">
                      <User className="size-3.5" aria-hidden />
                      {e.actor_user_id ? (
                        <Link
                          to={`/admin/users/${e.actor_user_id}`}
                          className="text-foreground hover:underline"
                        >
                          {e.actor_name ?? e.actor_email}
                        </Link>
                      ) : (
                        t(`admin.problems.actor.${e.actor_type}`, {
                          defaultValue: e.actor_type,
                        })
                      )}
                      {e.actor_email && (
                        <>
                          <span>{e.actor_email}</span>
                          <CopyButton value={e.actor_email} label={t('admin.dayUsers.copyEmail')} />
                        </>
                      )}
                    </span>
                    {e.ip_address && (
                      <span className="flex items-center gap-1">
                        <Globe className="size-3.5" aria-hidden /> {e.ip_address}
                      </span>
                    )}
                    {e.request_id && (
                      <span className="flex items-center gap-1 font-mono">
                        <Hash className="size-3.5" aria-hidden /> {e.request_id.slice(0, 12)}
                        <CopyButton value={e.request_id} label={t('admin.problems.copyRequest')} />
                      </span>
                    )}
                  </p>
                </li>
              ))}
            </ul>
          </>
        )}
      </DialogContent>
    </Dialog>
  )
}
