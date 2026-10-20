import { ArrowRight, Bot, Pencil, Plus, ShieldAlert, Trash2, User as UserIcon } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/misc'
import { useActivity } from '@/features/data/overview-api'
import { useActiveOrganization, useCan } from '@/features/organizations/api'
import { formatDateTime, formatRelative } from '@/lib/format'
import { cn } from '@/lib/utils'

import { describeActivity, useActorLabel } from './labels'

const ICONS: Record<string, typeof Plus> = {
  'records.create': Plus,
  'records.update': Pencil,
  'records.delete': Trash2,
  'records.bulk_delete': Trash2,
}

/** Recent changes as a compact table: what, who, when. Refreshes every 30 seconds. */
export function ActivityFeed({
  scope = 'data',
  resourceId,
  title,
  limit = 8,
  className,
}: {
  scope?: 'data' | 'all'
  resourceId?: string
  title?: string
  limit?: number
  className?: string
}) {
  const { t } = useTranslation()
  const { organization } = useActiveOrganization()
  const canAudit = useCan('audit.read')
  const [expanded, setExpanded] = useState(false)
  const { data, isLoading } = useActivity(organization?.id, {
    scope,
    resourceId,
    limit: expanded ? 50 : limit,
  })
  const actor = useActorLabel()

  return (
    <Card className={cn('flex flex-col', className)}>
      <CardHeader className="flex-row items-center justify-between">
        <CardTitle className="text-sm font-medium">{title ?? t('activity.title')}</CardTitle>
        {canAudit ? (
          <Link
            to="/app/security/audit-logs"
            className="text-muted-foreground hover:text-foreground flex items-center gap-1 text-xs"
          >
            {t('dashboard.viewAll')} <ArrowRight className="size-3 rtl:rotate-180" aria-hidden />
          </Link>
        ) : (
          data &&
          data.length >= limit && (
            <button
              type="button"
              className="text-muted-foreground hover:text-foreground text-xs"
              onClick={() => setExpanded((v) => !v)}
            >
              {expanded ? t('activity.showLess') : t('activity.showMore')}
            </button>
          )
        )}
      </CardHeader>
      <CardContent className="flex-1 pt-2">
        {isLoading ? (
          <div className="space-y-2">
            {Array.from({ length: 4 }, (_, i) => (
              <Skeleton key={i} className="h-8" />
            ))}
          </div>
        ) : !data?.length ? (
          <p className="text-muted-foreground py-6 text-center text-sm">{t('activity.empty')}</p>
        ) : (
          <table className="w-full text-sm">
            <caption className="sr-only">{title ?? t('activity.title')}</caption>
            <thead className="sr-only">
              <tr>
                <th>{t('activity.what')}</th>
                <th>{t('activity.who')}</th>
                <th>{t('activity.when')}</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {data.map((item) => {
                const Icon =
                  item.status !== 'success'
                    ? ShieldAlert
                    : (ICONS[item.action] ?? (item.actor_kind === 'embed' ? Bot : UserIcon))
                return (
                  <tr key={item.id} className="group">
                    {/* w-full + max-w-0 lets the description truncate instead of widening the table. */}
                    <td className="w-full max-w-0 py-2 pe-3">
                      <span className="flex min-w-0 items-center gap-2.5">
                        <span
                          className={cn(
                            'grid size-7 shrink-0 place-items-center rounded-md',
                            item.status === 'success'
                              ? 'bg-muted text-muted-foreground'
                              : 'bg-destructive/10 text-destructive',
                          )}
                        >
                          <Icon className="size-3.5" aria-hidden />
                        </span>
                        <span className="min-w-0">
                          <span className="block truncate">{describeActivity(item, t)}</span>
                          <span className="text-muted-foreground block truncate text-xs sm:hidden">
                            {actor(item)}
                          </span>
                        </span>
                      </span>
                    </td>
                    <td className="text-muted-foreground hidden py-2 pe-3 whitespace-nowrap sm:table-cell">
                      {actor(item)}
                    </td>
                    <td
                      className="text-muted-foreground py-2 text-end whitespace-nowrap tabular-nums"
                      title={formatDateTime(item.at)}
                    >
                      {formatRelative(item.at)}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        )}
      </CardContent>
    </Card>
  )
}
