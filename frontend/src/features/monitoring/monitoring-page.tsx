import { Activity, RefreshCw } from 'lucide-react'
import { useCallback, useMemo } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { toast } from 'sonner'

import type { ChartTokens } from '@/components/charts/tokens'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { ErrorMessage } from '@/components/ui/error-message'
import { EmptyState, PageHeader, Skeleton } from '@/components/ui/misc'
import { ConnectionStatusBadge } from '@/components/ui/status-badge'
import { RankedChart, StackedDailyChart } from '@/features/analytics/charts'
import { AuditTable } from '@/features/security/audit-table'
import { useActiveOrganization, useCan } from '@/features/organizations/api'
import { formatDateTime } from '@/lib/format'

import { useCheckConnections, useMonitoring } from './api'

/** Every top problem is a failure or denial: one meaning, one color. */
const problemColor = (_: unknown, tk: ChartTokens) => tk.problem

export function MonitoringPage() {
  const { t } = useTranslation()
  const { organization } = useActiveOrganization()
  const canRead = useCan('monitoring.read')
  const canCheck = useCan('connection.manage')
  const { data, isLoading, error } = useMonitoring(organization?.id, canRead)
  const check = useCheckConnections(organization?.id ?? '')
  const timeline = useMemo(() => data?.timeline ?? [], [data])
  const dates = useMemo(() => timeline.map((d) => d.date), [timeline])
  const securitySeries = useCallback(
    (tk: ChartTokens) => [
      { name: t('charts.failures'), values: timeline.map((d) => d.failures), color: tk.series[0] },
      { name: t('charts.denials'), values: timeline.map((d) => d.denials), color: tk.series[1] },
      {
        name: t('charts.failedLogins'),
        values: timeline.map((d) => d.failed_logins),
        color: tk.series[2],
      },
    ],
    [timeline, t],
  )

  if (!canRead) {
    return (
      <>
        <PageHeader title={t('monitoring.title')} />
        <EmptyState icon={<Activity />} title={t('monitoring.noAccess')} />
      </>
    )
  }

  return (
    <>
      <PageHeader
        title={t('monitoring.title')}
        description={t('monitoring.description')}
        actions={
          canCheck && (
            <Button
              variant="outline"
              loading={check.isPending}
              onClick={() =>
                check.mutate(undefined, { onSuccess: () => toast.success(t('monitoring.checked')) })
              }
            >
              {!check.isPending && <RefreshCw />} {t('monitoring.checkAll')}
            </Button>
          )
        }
      />
      <ErrorMessage error={error ?? check.error} className="mb-4" />
      <div className="grid gap-4 lg:grid-cols-3">
        <StackedDailyChart
          className="lg:col-span-2"
          title={t('charts.securityEvents')}
          caption={t('charts.securityCaption')}
          dates={dates}
          series={securitySeries}
          loading={isLoading}
        />
        <RankedChart
          title={t('charts.topProblems')}
          items={data?.top_problems ?? []}
          showTotal={false}
          colorFor={problemColor}
          loading={isLoading}
        />
      </div>

      <Card className="mt-4">
        <CardHeader className="flex-row items-center justify-between">
          <CardTitle className="text-sm font-medium">{t('monitoring.connections')}</CardTitle>
          {data && (
            <span className="text-muted-foreground text-xs">
              {data.summary.connections_total - data.summary.connections_unhealthy}/
              {data.summary.connections_total} {t('connectionStatus.healthy').toLowerCase()}
            </span>
          )}
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <Skeleton className="h-16" />
          ) : data?.connections.length ? (
            <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {data.connections.map((c) => (
                <li key={c.id} className="rounded-lg border p-3">
                  <div className="flex items-center justify-between gap-2">
                    <p className="truncate text-sm font-medium">{c.name}</p>
                    <ConnectionStatusBadge status={c.status} />
                  </div>
                  <Link
                    className="text-muted-foreground text-xs hover:underline"
                    to={`/app/projects/${c.project_id}`}
                  >
                    {c.project_name}
                  </Link>
                  <p className="text-muted-foreground mt-1 text-xs">
                    {c.last_checked_at
                      ? formatDateTime(c.last_checked_at)
                      : t('connections.neverChecked')}
                  </p>
                  {c.last_error && <p className="text-destructive mt-1 text-xs">{c.last_error}</p>}
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-muted-foreground text-sm">{t('connections.empty')}</p>
          )}
        </CardContent>
      </Card>

      <h2 className="mt-8 mb-3 font-semibold">{t('monitoring.events')}</h2>
      {data && data.recent_events.length === 0 ? (
        <EmptyState icon={<Activity />} title={t('monitoring.noEvents')} />
      ) : (
        <AuditTable entries={data?.recent_events} loading={isLoading} />
      )}
    </>
  )
}
