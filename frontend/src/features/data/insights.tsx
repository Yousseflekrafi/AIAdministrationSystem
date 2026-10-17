import { useCallback, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { rankedBars, timeSeries } from '@/components/charts/builders'
import { ChartCard } from '@/components/charts/chart-card'
import { useChartKind } from '@/components/charts/use-chart-kind'
import { EChart } from '@/components/charts/echart'
import type { ChartTokens } from '@/components/charts/tokens'
import { useChartContext } from '@/components/charts/use-chart-context'
import { NativeSelect } from '@/components/ui/input'
import { useAggregate } from '@/features/analytics/api'
import { formatDate } from '@/lib/format'
import type { QueryFilter, ResourceView } from '@/lib/types'

import { chartableFields, defaultGroupField, TIME } from './chartable'
import { bucketFilters } from './drill-filters'

const OTHER = '__other__'

export function ResourceInsights({
  resource,
  search,
  filters,
  onDrill,
}: {
  resource: ResourceView
  search: string
  filters: QueryFilter[]
  /** Click a bar or row: narrow the table to that category or period. */
  onDrill?: (filters: QueryFilter[]) => void
}) {
  const { t } = useTranslation()
  const ctx = useChartContext()
  const fields = useMemo(() => chartableFields(resource), [resource])
  const [field, setField] = useState<string | null>(() =>
    defaultGroupField(fields, resource.primary_key),
  )
  const [bucket, setBucket] = useState<'day' | 'week' | 'month'>('month')
  const { data, isLoading, isFetching, error } = useAggregate(resource.id, {
    field,
    bucket,
    search,
    filters,
  })
  const fieldView = fields.find((f) => f.name === field)
  const [kind, setKind] = useChartKind('insights-time')

  const items = useMemo(() => {
    if (!data || data.kind !== 'category') return []
    const label = (key: string | number | boolean | null) =>
      key === null
        ? t('charts.empty')
        : typeof key === 'boolean'
          ? key
            ? t('data.yes')
            : t('data.no')
          : String(key)
    const rows = data.buckets.map((b) => ({
      key: String(b.key),
      label: label(b.key),
      value: b.count,
    }))
    const rest = data.total - rows.reduce((a, b) => a + b.value, 0)
    return rest > 0 ? [...rows, { key: OTHER, label: t('charts.other'), value: rest }] : rows
  }, [data, t])

  const build = useCallback(
    (tk: ChartTokens) => {
      if (data?.kind === 'time') {
        return timeSeries(
          kind,
          tk,
          data.buckets.map((b) => String(b.key)),
          [{ name: resource.label, values: data.buckets.map((b) => b.count), color: tk.series[0] }],
          { ...ctx, stacked: false, granularity: bucket },
        )
      }
      // "Other" folds the tail into one neutral bar instead of inventing more hues.
      return rankedBars(
        tk,
        items.map((i) => ({
          label: i.label,
          value: i.value,
          color: i.key === OTHER ? tk.neutral : undefined,
        })),
        { color: tk.series[0], rtl: ctx.rtl, name: resource.label },
      )
    },
    [data, items, resource.label, ctx, bucket, kind],
  )

  const drillAt = (index: number) => {
    if (!onDrill || !field || !data) return
    if (data.kind === 'time') {
      const b = data.buckets[index]
      if (b) onDrill(bucketFilters(field, b.key, true, bucket))
      return
    }
    const item = items[index]
    const b = data.buckets.find((x) => String(x.key) === item?.key)
    if (item && item.key !== OTHER && b) onDrill(bucketFilters(field, b.key, false))
  }

  if (fields.length === 0) return null
  const title =
    data?.kind === 'time'
      ? t('charts.overTime')
      : t('charts.distribution', { field: fieldView?.label ?? '' })
  const table =
    data?.kind === 'time'
      ? {
          columns: [t('charts.date'), t('charts.count')],
          rows: data.buckets.map((b) => [
            formatDate(
              String(b.key),
              bucket === 'month' ? { month: 'long', year: 'numeric', timeZone: 'UTC' } : undefined,
            ),
            b.count,
          ]),
        }
      : {
          columns: [fieldView?.label ?? '', t('charts.count')],
          rows: items.map((i) => [i.label, i.value]),
        }
  const tableWithDrill = { ...table, onRowClick: onDrill ? drillAt : undefined }

  return (
    <ChartCard
      className="mb-4"
      title={title}
      headline={data?.total}
      caption={t('charts.matching')}
      loading={isLoading}
      empty={!isLoading && Boolean(error || (data && data.buckets.length === 0))}
      table={tableWithDrill}
      kind={data?.kind === 'time' ? kind : undefined}
      onKindChange={setKind}
      actions={
        <div className="flex gap-2">
          <NativeSelect
            aria-label={t('charts.chartBy')}
            className="h-8 w-40 text-xs"
            value={field ?? ''}
            onChange={(e) => setField(e.target.value)}
          >
            {fields.map((f) => (
              <option key={f.name} value={f.name}>
                {f.label}
              </option>
            ))}
          </NativeSelect>
          {fieldView && TIME.has(fieldView.category) && (
            <NativeSelect
              aria-label={t('charts.bucket.day')}
              className="h-8 w-32 text-xs"
              value={bucket}
              onChange={(e) => setBucket(e.target.value as 'day' | 'week' | 'month')}
            >
              {(['day', 'week', 'month'] as const).map((b) => (
                <option key={b} value={b}>
                  {t(`charts.bucket.${b}`)}
                </option>
              ))}
            </NativeSelect>
          )}
        </div>
      }
    >
      <EChart
        build={build}
        label={title}
        dimmed={isFetching}
        pointAxis={data?.kind === 'time' ? 'x' : 'y'}
        onPointClick={
          onDrill ? (i) => drillAt(data?.kind === 'time' ? i : items.length - 1 - i) : undefined
        }
        height={data?.kind === 'time' ? 240 : Math.max(140, items.length * 30 + 16)}
      />
    </ChartCard>
  )
}
