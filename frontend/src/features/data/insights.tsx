import { useCallback, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { rankedBars, timeBars } from '@/components/charts/builders'
import { ChartCard } from '@/components/charts/chart-card'
import { EChart } from '@/components/charts/echart'
import type { ChartTokens } from '@/components/charts/tokens'
import { useChartContext } from '@/components/charts/use-chart-context'
import { NativeSelect } from '@/components/ui/input'
import { useAggregate } from '@/features/analytics/api'
import { formatDate } from '@/lib/format'
import type { FieldView, QueryFilter, ResourceView } from '@/lib/types'

import { CATEGORY, chartableFields, TIME } from './chartable'

const PREFERRED = /^(status|state|plan|country|category|type|kind|level|role|currency|method)$/i
const OTHER = '__other__'

function defaultField(fields: FieldView[], pk: string | null): string | null {
  const categorical = fields.filter((f) => CATEGORY.has(f.category) && f.name !== pk)
  return (
    categorical.find((f) => PREFERRED.test(f.name))?.name ??
    fields.find((f) => TIME.has(f.category))?.name ??
    categorical[0]?.name ??
    null
  )
}

export function ResourceInsights({
  resource,
  search,
  filters,
}: {
  resource: ResourceView
  search: string
  filters: QueryFilter[]
}) {
  const { t } = useTranslation()
  const ctx = useChartContext()
  const fields = useMemo(() => chartableFields(resource), [resource])
  const [field, setField] = useState<string | null>(() =>
    defaultField(fields, resource.primary_key),
  )
  const [bucket, setBucket] = useState<'day' | 'week' | 'month'>('month')
  const { data, isLoading, isFetching, error } = useAggregate(resource.id, {
    field,
    bucket,
    search,
    filters,
  })
  const fieldView = fields.find((f) => f.name === field)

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
        return timeBars(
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
    [data, items, resource.label, ctx, bucket],
  )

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

  return (
    <ChartCard
      className="mb-4"
      title={title}
      headline={data?.total}
      caption={t('charts.matching')}
      loading={isLoading}
      empty={!isLoading && Boolean(error || (data && data.buckets.length === 0))}
      table={table}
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
        height={data?.kind === 'time' ? 240 : Math.max(140, items.length * 30 + 16)}
      />
    </ChartCard>
  )
}
