import { Activity, RefreshCw } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { ErrorMessage } from '@/components/ui/error-message'
import { EmptyState, PageHeader, Skeleton } from '@/components/ui/misc'
import { Stat } from '@/components/ui/stat'
import { ConnectionStatusBadge } from '@/components/ui/status-badge'
import { AuditTable } from '@/features/security/audit-table'
import { useActiveOrganization, useCan } from '@/features/organizations/api'
import { formatDateTime } from '@/lib/format'

import { useCheckConnections, useMonitoring } from './api'

export function MonitoringPage() {
  const { t } = useTranslation()
  const { organization } = useActiveOrganization()
  const canRead = useCan('monitoring.read')
  const canCheck = useCan('connection.manage')
  const { data, isLoading, error } = useMonitoring(organization?.id, canRead)
  const check = useCheckConnections(organization?.id ?? '')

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
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <Stat label={t('monitoring.connections')} value={data?.summary.connections_total} />
        <Stat
          label={t('monitoring.unhealthy')}
          value={data?.summary.connections_unhealthy}
          tone="destructive"
        />
        <Stat label={t('monitoring.failures')} value={data?.summary.failures_24h} tone="warning" />
        <Stat label={t('monitoring.denials')} value={data?.summary.denials_24h} tone="warning" />
        <Stat
          label={t('monitoring.failedLogins')}
          value={data?.summary.failed_logins_24h}
          tone="warning"
        />
      </div>

      <Card className="mt-6">
        <CardHeader>
          <CardTitle>{t('monitoring.connections')}</CardTitle>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          {isLoading ? (
            <Skeleton className="h-16" />
          ) : data?.connections.length ? (
            <table className="w-full text-sm">
              <thead className="text-muted-foreground border-b text-xs">
                <tr>
                  <th className="py-2 pe-3 text-start font-medium">{t('connections.name')}</th>
                  <th className="px-3 py-2 text-start font-medium">{t('monitoring.project')}</th>
                  <th className="px-3 py-2 text-start font-medium">{t('admin.status')}</th>
                  <th className="px-3 py-2 text-start font-medium">{t('monitoring.lastError')}</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {data.connections.map((c) => (
                  <tr key={c.id}>
                    <td className="py-2 pe-3 font-medium">{c.name}</td>
                    <td className="px-3 py-2">
                      <Link className="hover:underline" to={`/app/projects/${c.project_id}`}>
                        {c.project_name}
                      </Link>
                    </td>
                    <td className="px-3 py-2">
                      <ConnectionStatusBadge status={c.status} />
                      <span className="text-muted-foreground block text-xs">
                        {c.last_checked_at
                          ? formatDateTime(c.last_checked_at)
                          : t('connections.neverChecked')}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-xs">
                      {c.last_error ? (
                        <span className="text-destructive">{c.last_error}</span>
                      ) : (
                        <span className="text-muted-foreground">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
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
