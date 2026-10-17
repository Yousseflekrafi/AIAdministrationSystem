import { useCallback } from 'react'
import { useTranslation } from 'react-i18next'

import { rankedBars, type SeriesSpec, timeSeries } from '@/components/charts/builders'
import { ChartCard } from '@/components/charts/chart-card'
import { useChartKind } from '@/components/charts/use-chart-kind'
import { EChart } from '@/components/charts/echart'
import type { ChartTokens } from '@/components/charts/tokens'
import { useChartContext } from '@/components/charts/use-chart-context'
import { formatDate } from '@/lib/format'

import type { DailyActivity, DailyCount, DailyOperations, NamedCount } from './api'

const sum = (values: number[]) => values.reduce((a, b) => a + b, 0)
const NONE: never[] = []

/** Daily stacked columns: succeeded (blue) vs failed-or-denied (red). */
export function ActivityChart({
  data,
  title,
  loading,
  className,
  caption,
  onDayClick,
}: {
  data: DailyActivity[] | undefined
  title?: string
  loading?: boolean
  className?: string
  caption?: string
  /** Drill-down: called with the ISO date of the clicked day (chart or table row). */
  onDayClick?: (date: string) => void
}) {
  const { t } = useTranslation()
  const ctx = useChartContext()
  const [kind, setKind] = useChartKind('activity')
  const rows = data ?? NONE
  const build = useCallback(
    (tk: ChartTokens) =>
      timeSeries(
        kind,
        tk,
        rows.map((r) => r.date),
        [
          { name: t('charts.succeeded'), values: rows.map((r) => r.succeeded), color: tk.ok },
          { name: t('charts.problems'), values: rows.map((r) => r.problems), color: tk.problem },
        ],
        ctx,
      ),
    [rows, t, ctx, kind],
  )
  const total = sum(rows.map((r) => r.succeeded + r.problems))
  return (
    <ChartCard
      className={className}
      title={title ?? t('charts.activity')}
      headline={total}
      caption={caption ?? t('charts.activityCaption', { days: rows.length })}
      loading={loading}
      kind={kind}
      onKindChange={setKind}
      empty={!loading && total === 0}
      table={{
        columns: [t('charts.date'), t('charts.succeeded'), t('charts.problems')],
        rows: rows.map((r) => [formatDate(r.date), r.succeeded, r.problems]),
        onRowClick: onDayClick ? (i) => rows[i] && onDayClick(rows[i].date) : undefined,
      }}
    >
      <EChart
        build={build}
        label={title ?? t('charts.activity')}
        height={240}
        onPointClick={onDayClick ? (i) => rows[i] && onDayClick(rows[i].date) : undefined}
      />
    </ChartCard>
  )
}

/** Daily stacked columns of record changes by kind (categorical slots 1-3). */
export function OperationsChart({
  data,
  className,
  onDayClick,
}: {
  data: DailyOperations[]
  className?: string
  onDayClick?: (date: string) => void
}) {
  const { t } = useTranslation()
  const ctx = useChartContext()
  const [kind, setKind] = useChartKind('operations')
  const build = useCallback(
    (tk: ChartTokens) =>
      timeSeries(
        kind,
        tk,
        data.map((r) => r.date),
        [
          { name: t('charts.created'), values: data.map((r) => r.create), color: tk.series[0] },
          { name: t('charts.updated'), values: data.map((r) => r.update), color: tk.series[1] },
          { name: t('charts.deleted'), values: data.map((r) => r.delete), color: tk.series[2] },
        ],
        ctx,
      ),
    [data, t, ctx, kind],
  )
  const total = sum(data.map((r) => r.create + r.update + r.delete))
  return (
    <ChartCard
      className={className}
      title={t('charts.operations')}
      headline={total}
      caption={t('charts.operationsCaption', { days: data.length })}
      empty={total === 0}
      kind={kind}
      onKindChange={setKind}
      table={{
        columns: [t('charts.date'), t('charts.created'), t('charts.updated'), t('charts.deleted')],
        rows: data.map((r) => [formatDate(r.date), r.create, r.update, r.delete]),
        onRowClick: onDayClick ? (i) => data[i] && onDayClick(data[i].date) : undefined,
      }}
    >
      <EChart
        build={build}
        label={t('charts.operations')}
        height={240}
        onPointClick={onDayClick ? (i) => data[i] && onDayClick(data[i].date) : undefined}
      />
    </ChartCard>
  )
}

/** Ranked horizontal bars - one hue unless a per-item meaning color is given. */
export function RankedChart({
  title,
  items,
  caption,
  showTotal = true,
  colorFor,
  loading,
  className,
  height,
  onItemClick,
}: {
  title: string
  items: (NamedCount & { label?: string })[]
  caption?: string
  showTotal?: boolean
  colorFor?: (item: NamedCount, tokens: ChartTokens) => string
  loading?: boolean
  className?: string
  height?: number
  /** Drill-down: called with the clicked item (bar or table row). */
  onItemClick?: (item: NamedCount) => void
}) {
  const { t } = useTranslation()
  const { rtl } = useChartContext()
  const build = useCallback(
    (tk: ChartTokens) =>
      rankedBars(
        tk,
        items.map((i) => ({ label: i.label ?? i.name, value: i.count, color: colorFor?.(i, tk) })),
        { color: tk.series[0], rtl, name: title },
      ),
    [items, colorFor, rtl, title],
  )
  const total = sum(items.map((i) => i.count))
  return (
    <ChartCard
      className={className}
      title={title}
      headline={showTotal ? total : undefined}
      caption={caption}
      loading={loading}
      empty={!loading && items.length === 0}
      table={{
        columns: [t('charts.name'), t('charts.count')],
        rows: items.map((i) => [i.label ?? i.name, i.count]),
        onRowClick: onItemClick ? (i) => items[i] && onItemClick(items[i]) : undefined,
      }}
    >
      <EChart
        build={build}
        label={title}
        height={height ?? Math.max(120, items.length * 34 + 16)}
        pointAxis="y"
        // Categories are drawn bottom-up, so axis index 0 is the last item.
        onPointClick={
          onItemClick
            ? (i) => {
                const item = items[items.length - 1 - i]
                if (item) onItemClick(item)
              }
            : undefined
        }
      />
    </ChartCard>
  )
}

/** One daily series as a line with an area wash. */
export function DailyLineChart({
  title,
  data,
  caption,
  colorKey = 0,
  loading,
  className,
  chartId,
  onDayClick,
}: {
  title: string
  data: DailyCount[] | undefined
  caption?: string
  colorKey?: 0 | 1 | 2
  loading?: boolean
  className?: string
  /** Remembers the bar/line choice under this id. */
  chartId?: string
  /** Drill-down: called with the ISO date of the clicked day (chart or table row). */
  onDayClick?: (date: string) => void
}) {
  const { t } = useTranslation()
  const ctx = useChartContext()
  const [kind, setKind] = useChartKind(chartId ?? `daily-${title}`, 'line')
  const rows = data ?? NONE
  const build = useCallback(
    (tk: ChartTokens) =>
      timeSeries(
        kind,
        tk,
        rows.map((r) => r.date),
        [{ name: title, values: rows.map((r) => r.count), color: tk.series[colorKey] }],
        ctx,
      ),
    [rows, title, colorKey, ctx, kind],
  )
  return (
    <ChartCard
      className={className}
      title={title}
      headline={sum(rows.map((r) => r.count))}
      caption={caption}
      loading={loading}
      kind={kind}
      onKindChange={setKind}
      table={{
        columns: [t('charts.date'), title],
        rows: rows.map((r) => [formatDate(r.date), r.count]),
        onRowClick: onDayClick ? (i) => rows[i] && onDayClick(rows[i].date) : undefined,
      }}
    >
      <EChart
        build={build}
        label={title}
        height={200}
        onPointClick={onDayClick ? (i) => rows[i] && onDayClick(rows[i].date) : undefined}
      />
    </ChartCard>
  )
}

/** Generic daily stacked chart for arbitrary series (e.g. security events). */
export function StackedDailyChart({
  title,
  dates,
  series,
  caption,
  loading,
  className,
  onDayClick,
}: {
  title: string
  dates: string[]
  series: (tokens: ChartTokens) => SeriesSpec[]
  caption?: string
  loading?: boolean
  className?: string
  /** Drill-down: called with the ISO date of the clicked day (chart or table row). */
  onDayClick?: (date: string) => void
}) {
  const { t } = useTranslation()
  const ctx = useChartContext()
  const [kind, setKind] = useChartKind(`stacked-${title}`)
  const build = useCallback(
    (tk: ChartTokens) => timeSeries(kind, tk, dates, series(tk), ctx),
    [dates, series, ctx, kind],
  )
  // Table and totals use the light tokens only for names/values (colors are irrelevant there).
  const specs = series({ series: ['', '', ''] } as unknown as ChartTokens)
  const total = sum(specs.flatMap((s) => s.values))
  return (
    <ChartCard
      className={className}
      title={title}
      headline={total}
      caption={caption}
      loading={loading}
      kind={kind}
      onKindChange={setKind}
      table={{
        columns: [t('charts.date'), ...specs.map((s) => s.name)],
        rows: dates.map((d, i) => [formatDate(d), ...specs.map((s) => s.values[i] ?? 0)]),
        onRowClick: onDayClick ? (i) => dates[i] && onDayClick(dates[i]) : undefined,
      }}
    >
      <EChart
        build={build}
        label={title}
        height={240}
        onPointClick={onDayClick ? (i) => dates[i] && onDayClick(dates[i]) : undefined}
      />
    </ChartCard>
  )
}
