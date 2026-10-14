import { useCallback } from 'react'
import { useTranslation } from 'react-i18next'

import { rankedBars, type SeriesSpec, timeBars, timeLine } from '@/components/charts/builders'
import { ChartCard } from '@/components/charts/chart-card'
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
}: {
  data: DailyActivity[] | undefined
  title?: string
  loading?: boolean
  className?: string
}) {
  const { t } = useTranslation()
  const ctx = useChartContext()
  const rows = data ?? NONE
  const build = useCallback(
    (tk: ChartTokens) =>
      timeBars(
        tk,
        rows.map((r) => r.date),
        [
          { name: t('charts.succeeded'), values: rows.map((r) => r.succeeded), color: tk.ok },
          { name: t('charts.problems'), values: rows.map((r) => r.problems), color: tk.problem },
        ],
        ctx,
      ),
    [rows, t, ctx],
  )
  const total = sum(rows.map((r) => r.succeeded + r.problems))
  return (
    <ChartCard
      className={className}
      title={title ?? t('charts.activity')}
      headline={total}
      caption={t('charts.activityCaption', { days: rows.length })}
      loading={loading}
      empty={!loading && total === 0}
      table={{
        columns: [t('charts.date'), t('charts.succeeded'), t('charts.problems')],
        rows: rows.map((r) => [formatDate(r.date), r.succeeded, r.problems]),
      }}
    >
      <EChart build={build} label={title ?? t('charts.activity')} height={240} />
    </ChartCard>
  )
}

/** Daily stacked columns of record changes by kind (categorical slots 1-3). */
export function OperationsChart({
  data,
  className,
}: {
  data: DailyOperations[]
  className?: string
}) {
  const { t } = useTranslation()
  const ctx = useChartContext()
  const build = useCallback(
    (tk: ChartTokens) =>
      timeBars(
        tk,
        data.map((r) => r.date),
        [
          { name: t('charts.created'), values: data.map((r) => r.create), color: tk.series[0] },
          { name: t('charts.updated'), values: data.map((r) => r.update), color: tk.series[1] },
          { name: t('charts.deleted'), values: data.map((r) => r.delete), color: tk.series[2] },
        ],
        ctx,
      ),
    [data, t, ctx],
  )
  const total = sum(data.map((r) => r.create + r.update + r.delete))
  return (
    <ChartCard
      className={className}
      title={t('charts.operations')}
      headline={total}
      caption={t('charts.operationsCaption', { days: data.length })}
      empty={total === 0}
      table={{
        columns: [t('charts.date'), t('charts.created'), t('charts.updated'), t('charts.deleted')],
        rows: data.map((r) => [formatDate(r.date), r.create, r.update, r.delete]),
      }}
    >
      <EChart build={build} label={t('charts.operations')} height={240} />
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
}: {
  title: string
  items: (NamedCount & { label?: string })[]
  caption?: string
  showTotal?: boolean
  colorFor?: (item: NamedCount, tokens: ChartTokens) => string
  loading?: boolean
  className?: string
  height?: number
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
      }}
    >
      <EChart
        build={build}
        label={title}
        height={height ?? Math.max(120, items.length * 34 + 16)}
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
}: {
  title: string
  data: DailyCount[] | undefined
  caption?: string
  colorKey?: 0 | 1 | 2
  loading?: boolean
  className?: string
}) {
  const { t } = useTranslation()
  const ctx = useChartContext()
  const rows = data ?? NONE
  const build = useCallback(
    (tk: ChartTokens) =>
      timeLine(
        tk,
        rows.map((r) => r.date),
        { name: title, values: rows.map((r) => r.count), color: tk.series[colorKey] },
        ctx,
      ),
    [rows, title, colorKey, ctx],
  )
  return (
    <ChartCard
      className={className}
      title={title}
      headline={sum(rows.map((r) => r.count))}
      caption={caption}
      loading={loading}
      table={{
        columns: [t('charts.date'), title],
        rows: rows.map((r) => [formatDate(r.date), r.count]),
      }}
    >
      <EChart build={build} label={title} height={200} />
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
}: {
  title: string
  dates: string[]
  series: (tokens: ChartTokens) => SeriesSpec[]
  caption?: string
  loading?: boolean
  className?: string
}) {
  const { t } = useTranslation()
  const ctx = useChartContext()
  const build = useCallback(
    (tk: ChartTokens) => timeBars(tk, dates, series(tk), ctx),
    [dates, series, ctx],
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
      table={{
        columns: [t('charts.date'), ...specs.map((s) => s.name)],
        rows: dates.map((d, i) => [formatDate(d), ...specs.map((s) => s.values[i] ?? 0)]),
      }}
    >
      <EChart build={build} label={title} height={240} />
    </ChartCard>
  )
}
