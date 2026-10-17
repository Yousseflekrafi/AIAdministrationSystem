import { BarChart3, LineChart, Table2 } from 'lucide-react'
import { type ReactNode, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/misc'
import { cn } from '@/lib/utils'

import type { ChartKind } from './builders'

function ChartKindToggle({
  value,
  onChange,
}: {
  value: ChartKind
  onChange: (k: ChartKind) => void
}) {
  const { t } = useTranslation()
  return (
    <div
      role="radiogroup"
      aria-label={t('charts.chartType')}
      className="bg-muted me-1 inline-flex rounded-md p-0.5"
    >
      {(
        [
          ['bar', BarChart3, t('charts.bars')],
          ['line', LineChart, t('charts.lines')],
        ] as const
      ).map(([kind, Icon, label]) => (
        <button
          key={kind}
          type="button"
          role="radio"
          aria-checked={value === kind}
          aria-label={label}
          title={label}
          onClick={() => onChange(kind)}
          className={cn(
            'inline-flex size-7 items-center justify-center rounded-[5px] transition-colors [&_svg]:size-3.5',
            value === kind
              ? 'bg-background text-foreground shadow-xs'
              : 'text-muted-foreground hover:text-foreground',
          )}
        >
          <Icon />
        </button>
      ))}
    </div>
  )
}

export interface TableView {
  columns: string[]
  rows: (string | number)[][]
  /** Makes rows activatable (the table twin of a clickable chart). */
  onRowClick?: (index: number) => void
}

/**
 * A chart with its accessible twin: every chart can flip to a plain table, so no
 * value is only reachable by hovering or by color.
 */
export function ChartCard({
  title,
  headline,
  caption,
  table,
  loading,
  empty,
  actions,
  kind,
  onKindChange,
  className,
  children,
}: {
  title: string
  headline?: string | number
  caption?: string
  table?: TableView
  loading?: boolean
  empty?: boolean
  actions?: ReactNode
  /** Time series only: show a bar/line switch. */
  kind?: ChartKind
  onKindChange?: (kind: ChartKind) => void
  className?: string
  children: ReactNode
}) {
  const { t } = useTranslation()
  const [asTable, setAsTable] = useState(false)
  return (
    <Card className={cn('flex flex-col', className)}>
      <CardHeader className="flex-row items-start justify-between gap-3">
        <div className="min-w-0 space-y-1">
          <CardTitle className="text-sm font-medium">{title}</CardTitle>
          {headline !== undefined && (
            <p className="text-2xl font-semibold tracking-tight">
              {typeof headline === 'number' ? headline.toLocaleString() : headline}
              {caption && (
                <span className="text-muted-foreground ms-2 text-xs font-normal">{caption}</span>
              )}
            </p>
          )}
        </div>
        <div className="flex shrink-0 items-center gap-1">
          {actions}
          {kind && onKindChange && !asTable && (
            <ChartKindToggle value={kind} onChange={onKindChange} />
          )}
          {table && (
            <Button
              variant="ghost"
              size="icon"
              className="size-8"
              aria-pressed={asTable}
              aria-label={asTable ? t('charts.showChart') : t('charts.showTable')}
              title={asTable ? t('charts.showChart') : t('charts.showTable')}
              onClick={() => setAsTable((v) => !v)}
            >
              {asTable ? <BarChart3 /> : <Table2 />}
            </Button>
          )}
        </div>
      </CardHeader>
      <CardContent className="flex-1 pt-3">
        {loading ? (
          <Skeleton className="h-56" />
        ) : empty ? (
          <p className="text-muted-foreground flex h-40 items-center justify-center text-sm">
            {t('charts.noData')}
          </p>
        ) : asTable && table ? (
          <div className="max-h-64 overflow-auto">
            <table className="w-full text-sm">
              <thead className="text-muted-foreground border-b text-xs">
                <tr>
                  {table.columns.map((c) => (
                    <th key={c} className="py-1.5 pe-3 text-start font-medium">
                      {c}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y">
                {table.rows.map((row, i) => (
                  <tr
                    key={i}
                    className={cn(table.onRowClick && 'hover:bg-accent/40 cursor-pointer')}
                    tabIndex={table.onRowClick ? 0 : undefined}
                    onClick={table.onRowClick ? () => table.onRowClick?.(i) : undefined}
                    onKeyDown={
                      table.onRowClick
                        ? (e) => {
                            if (e.key === 'Enter' || e.key === ' ') {
                              e.preventDefault()
                              table.onRowClick?.(i)
                            }
                          }
                        : undefined
                    }
                  >
                    {row.map((cell, j) => (
                      <td
                        key={j}
                        className={cn('py-1.5 pe-3', typeof cell === 'number' && 'tabular-nums')}
                      >
                        {typeof cell === 'number' ? cell.toLocaleString() : cell}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          children
        )}
      </CardContent>
    </Card>
  )
}
