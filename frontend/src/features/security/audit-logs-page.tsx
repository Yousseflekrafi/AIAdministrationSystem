import { useQuery } from '@tanstack/react-query'
import { ScrollText } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import { ErrorMessage } from '@/components/ui/error-message'
import { EmptyState, PageHeader } from '@/components/ui/misc'
import { useOrganizationAnalytics } from '@/features/analytics/api'
import { EventsDialog } from '@/features/activity/events-dialog'
import { ActivityChart } from '@/features/analytics/charts'
import type { ActivityFilters } from '@/features/data/overview-api'
import { useActiveOrganization } from '@/features/organizations/api'
import { AuditTable } from '@/features/security/audit-table'
import { formatDate } from '@/lib/format'
import { api } from '@/lib/api'
import type { AuditLogEntry, Page } from '@/lib/types'

const PAGE_SIZE = 50

export function AuditLogsPage() {
  const [drillDay, setDrillDay] = useState<string | null>(null)
  const { t } = useTranslation()
  const { organization } = useActiveOrganization()
  const [offset, setOffset] = useState(0)
  const { data: analytics, isLoading: analyticsLoading } = useOrganizationAnalytics(
    organization?.id,
  )
  const canRead = organization?.permissions.includes('audit.read') ?? false
  const { data, isLoading, error } = useQuery({
    queryKey: ['audit-logs', organization?.id, offset],
    queryFn: ({ signal }) =>
      api<Page<AuditLogEntry>>('/audit-logs', {
        query: { organization_id: organization?.id, limit: PAGE_SIZE, offset },
        signal,
      }),
    enabled: Boolean(organization) && canRead,
  })

  if (!canRead) {
    return (
      <>
        <PageHeader title={t('audit.title')} />
        <EmptyState icon={<ScrollText />} title={t('audit.noAccess')} />
      </>
    )
  }

  return (
    <>
      <PageHeader title={t('audit.title')} description={t('audit.description')} />
      <ErrorMessage error={error} />
      <EventsDialog
        filters={drillDay ? ({ scope: 'all', day: drillDay } satisfies ActivityFilters) : null}
        title={t('drill.eventsOn', {
          date: drillDay ? formatDate(drillDay, { dateStyle: 'full', timeZone: 'UTC' }) : '',
        })}
        onClose={() => setDrillDay(null)}
      />
      <ActivityChart
        className="mb-4"
        data={analytics?.activity ?? undefined}
        loading={analyticsLoading}
        caption={t('drill.clickDay')}
        onDayClick={setDrillDay}
      />
      {data?.items.length === 0 ? (
        <EmptyState icon={<ScrollText />} title={t('audit.empty')} />
      ) : (
        <AuditTable entries={data?.items} loading={isLoading} />
      )}
      {data && data.total > PAGE_SIZE && (
        <div className="mt-4 flex items-center justify-between text-sm">
          <span className="text-muted-foreground">
            {t('audit.range', {
              from: offset + 1,
              to: Math.min(offset + PAGE_SIZE, data.total),
              total: data.total,
            })}
          </span>
          <div className="flex gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={offset === 0}
              onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
            >
              {t('audit.previous')}
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={offset + PAGE_SIZE >= data.total}
              onClick={() => setOffset(offset + PAGE_SIZE)}
            >
              {t('audit.next')}
            </Button>
          </div>
        </div>
      )}
    </>
  )
}
