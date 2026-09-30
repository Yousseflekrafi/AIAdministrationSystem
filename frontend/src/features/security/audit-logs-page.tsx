import { useQuery } from '@tanstack/react-query'
import { ScrollText } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { ErrorMessage } from '@/components/ui/error-message'
import { Badge, EmptyState, PageHeader, Skeleton } from '@/components/ui/misc'
import { useActiveOrganization } from '@/features/organizations/api'
import { api } from '@/lib/api'
import { formatDateTime } from '@/lib/format'
import type { AuditLogEntry, Page } from '@/lib/types'

const PAGE_SIZE = 50
const STATUS_TONE = { success: 'success', failure: 'destructive', denied: 'warning' } as const

export function AuditLogsPage() {
  const { t } = useTranslation()
  const { organization } = useActiveOrganization()
  const [offset, setOffset] = useState(0)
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
      <Card className="overflow-x-auto">
        {isLoading ? (
          <div className="space-y-2 p-5">
            {Array.from({ length: 5 }, (_, i) => (
              <Skeleton key={i} className="h-8" />
            ))}
          </div>
        ) : data?.items.length ? (
          <table className="w-full text-sm">
            <thead className="text-muted-foreground border-b text-start text-xs">
              <tr>
                <th className="px-4 py-2.5 text-start font-medium">{t('audit.time')}</th>
                <th className="px-4 py-2.5 text-start font-medium">{t('audit.action')}</th>
                <th className="px-4 py-2.5 text-start font-medium">{t('audit.status')}</th>
                <th className="px-4 py-2.5 text-start font-medium">{t('audit.target')}</th>
                <th className="px-4 py-2.5 text-start font-medium">{t('audit.ip')}</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {data.items.map((entry) => (
                <tr key={entry.id}>
                  <td className="text-muted-foreground px-4 py-2.5 whitespace-nowrap">
                    {formatDateTime(entry.created_at)}
                  </td>
                  <td className="px-4 py-2.5 font-mono text-xs">{entry.action}</td>
                  <td className="px-4 py-2.5">
                    <Badge tone={STATUS_TONE[entry.status]}>
                      {t(`audit.statuses.${entry.status}`)}
                    </Badge>
                  </td>
                  <td className="text-muted-foreground px-4 py-2.5 text-xs">
                    {entry.resource_type ?? '—'}
                  </td>
                  <td className="text-muted-foreground px-4 py-2.5 font-mono text-xs">
                    {entry.ip_address ?? '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <div className="p-5">
            <EmptyState icon={<ScrollText />} title={t('audit.empty')} />
          </div>
        )}
      </Card>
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
