import { ArrowRight } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { ErrorMessage } from '@/components/ui/error-message'
import { Skeleton } from '@/components/ui/misc'
import type { CellValue, QueryFilter } from '@/lib/types'
import { useEmbedStore } from '@/stores/embed-store'
import { formatNumber } from '@/lib/format'

import { useRecords } from './api'

export interface RecordsDrill {
  resourceId: string
  resourceLabel: string
  title: string
  filters: QueryFilter[]
}

const PREVIEW = 10

function show(value: CellValue | undefined): string {
  if (value === null || value === undefined) return '—'
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

function Preview({ drill }: { drill: RecordsDrill }) {
  const { t } = useTranslation()
  const embedded = useEmbedStore((s) => s.token !== null)
  // Same records endpoint as the table: permission engine, masking and audit apply.
  const { data, isLoading, error } = useRecords(drill.resourceId, {
    page: 1,
    pageSize: PREVIEW,
    sort: null,
    search: '',
    filters: drill.filters,
  })
  const columns = Object.keys(data?.items[0]?.values ?? {}).slice(0, 6)
  const link = `/app/data/${drill.resourceId}?filters=${encodeURIComponent(JSON.stringify(drill.filters))}`
  return (
    <>
      <DialogDescription>
        {data ? t('drill.records', { count: data.total, total: formatNumber(data.total) }) : '…'}
      </DialogDescription>
      <ErrorMessage error={error} />
      {isLoading ? (
        <Skeleton className="h-40" />
      ) : !data?.items.length ? (
        <p className="text-muted-foreground py-6 text-center text-sm">{t('drill.noRecords')}</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table className="w-full text-sm">
            <thead className="text-muted-foreground border-b text-xs">
              <tr>
                {columns.map((c) => (
                  <th key={c} className="px-3 py-2 text-start font-medium whitespace-nowrap">
                    {c}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y">
              {data.items.map((r, i) => (
                <tr key={r.id ?? i}>
                  {columns.map((c) => (
                    <td key={c} className="max-w-56 truncate px-3 py-2">
                      {show(r.values[c])}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {/* An embedded panel has no app pages to open. */}
      <div className={embedded ? 'hidden' : 'flex justify-end'}>
        <Button asChild>
          <Link to={link}>
            {t('drill.openTable', { resource: drill.resourceLabel })}
            <ArrowRight className="rtl:rotate-180" />
          </Link>
        </Button>
      </div>
    </>
  )
}

/** The records behind a chart point (a day, a category), opened in the full table on demand. */
export function RecordsDialog({
  drill,
  onClose,
  alternatives = [],
  onSwitch,
}: {
  drill: RecordsDrill | null
  onClose: () => void
  /** Other tables for the same point (e.g. every series of a stacked chart). */
  alternatives?: { drill: RecordsDrill; count: number }[]
  onSwitch?: (drill: RecordsDrill) => void
}) {
  return (
    <Dialog open={drill !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[85vh] max-w-3xl space-y-3 overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{drill?.title}</DialogTitle>
        </DialogHeader>
        {alternatives.length > 1 && (
          <div className="flex flex-wrap gap-1.5" role="tablist">
            {alternatives.map((a) => (
              <Button
                key={a.drill.resourceId}
                size="sm"
                role="tab"
                aria-selected={a.drill.resourceId === drill?.resourceId}
                variant={a.drill.resourceId === drill?.resourceId ? 'default' : 'outline'}
                onClick={() => onSwitch?.(a.drill)}
              >
                {a.drill.resourceLabel} · {formatNumber(a.count)}
              </Button>
            ))}
          </div>
        )}
        {drill && <Preview key={JSON.stringify(drill)} drill={drill} />}
      </DialogContent>
    </Dialog>
  )
}
