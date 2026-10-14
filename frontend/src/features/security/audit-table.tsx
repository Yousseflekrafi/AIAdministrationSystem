import { useTranslation } from 'react-i18next'

import { Card } from '@/components/ui/card'
import { Badge, Skeleton } from '@/components/ui/misc'
import { formatDateTime } from '@/lib/format'
import type { AuditLogEntry } from '@/lib/types'

const STATUS_TONE = { success: 'success', failure: 'destructive', denied: 'warning' } as const

export function AuditTable({
  entries,
  loading,
  showOrganization = false,
}: {
  entries: AuditLogEntry[] | undefined
  loading?: boolean
  showOrganization?: boolean
}) {
  const { t } = useTranslation()
  return (
    <Card className="overflow-x-auto">
      {loading ? (
        <div className="space-y-2 p-5">
          {Array.from({ length: 4 }, (_, i) => (
            <Skeleton key={i} className="h-8" />
          ))}
        </div>
      ) : (
        <table className="w-full text-sm">
          <thead className="text-muted-foreground border-b text-xs">
            <tr>
              <th className="px-4 py-2.5 text-start font-medium">{t('audit.time')}</th>
              <th className="px-4 py-2.5 text-start font-medium">{t('audit.action')}</th>
              <th className="px-4 py-2.5 text-start font-medium">{t('audit.status')}</th>
              <th className="px-4 py-2.5 text-start font-medium">{t('audit.target')}</th>
              {showOrganization && (
                <th className="px-4 py-2.5 text-start font-medium">{t('admin.organization')}</th>
              )}
              <th className="px-4 py-2.5 text-start font-medium">{t('audit.ip')}</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {(entries ?? []).map((entry) => (
              <tr key={entry.id}>
                <td className="text-muted-foreground px-4 py-2.5 whitespace-nowrap">
                  {formatDateTime(entry.created_at)}
                </td>
                <td className="px-4 py-2.5 font-mono text-xs">
                  {entry.action}
                  {typeof entry.details.reason === 'string' && (
                    <span className="text-muted-foreground"> · {entry.details.reason}</span>
                  )}
                </td>
                <td className="px-4 py-2.5">
                  <Badge tone={STATUS_TONE[entry.status]}>
                    {t(`audit.statuses.${entry.status}`)}
                  </Badge>
                </td>
                <td className="text-muted-foreground px-4 py-2.5 text-xs">
                  {typeof entry.details.resource === 'string'
                    ? entry.details.resource
                    : (entry.resource_type ?? '—')}
                  {entry.affected_count !== null && ` (${entry.affected_count})`}
                </td>
                {showOrganization && (
                  <td className="text-muted-foreground px-4 py-2.5 font-mono text-xs">
                    {entry.organization_id?.slice(0, 8) ?? '—'}
                  </td>
                )}
                <td className="text-muted-foreground px-4 py-2.5 font-mono text-xs">
                  {entry.ip_address ?? '—'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Card>
  )
}
