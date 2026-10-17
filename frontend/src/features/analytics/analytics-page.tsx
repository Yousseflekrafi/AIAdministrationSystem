import { Activity, Database, ExternalLink, Filter, Sparkles, TableProperties } from 'lucide-react'
import { useCallback, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { rankedBars, timeSeries } from '@/components/charts/builders'
import { ChartCard } from '@/components/charts/chart-card'
import { useChartKind } from '@/components/charts/use-chart-kind'
import { EChart } from '@/components/charts/echart'
import type { ChartTokens } from '@/components/charts/tokens'
import { useChartContext } from '@/components/charts/use-chart-context'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { NativeSelect } from '@/components/ui/input'
import { Badge, EmptyState, PageHeader, Skeleton } from '@/components/ui/misc'
import { StatTile } from '@/components/ui/stat-tile'
import { sumPoints } from '@/lib/series'
import { chartableFields, defaultGroupField, TIME } from '@/features/data/chartable'
import { FilterPanel } from '@/features/data/filter-panel'
import { bucketFilters } from '@/features/data/drill-filters'
import { RecordsDialog, type RecordsDrill } from '@/features/data/records-dialog'
import { useDataOverview } from '@/features/data/overview-api'
import { useActiveOrganization } from '@/features/organizations/api'
import { useResourceView } from '@/features/resources/api'
import { formatDate } from '@/lib/format'
import type { QueryFilter, ResourceView } from '@/lib/types'

import { type AggregateMetric, useAggregate } from './api'

const METRICS: AggregateMetric[] = ['count', 'sum', 'avg', 'min', 'max']
const NUMERIC = new Set(['integer', 'decimal', 'float'])

function Explorer({ resource }: { resource: ResourceView }) {
  const { t } = useTranslation()
  const ctx = useChartContext()
  const groupable = useMemo(
    () => chartableFields(resource).filter((f) => f.name !== resource.primary_key),
    [resource],
  )
  const numeric = useMemo(
    () =>
      resource.fields.filter(
        (f) => NUMERIC.has(f.category) && !f.masked && f.name !== resource.primary_key,
      ),
    [resource],
  )
  const [field, setField] = useState(
    () => defaultGroupField(groupable, resource.primary_key) ?? groupable[0]?.name ?? '',
  )
  const [metric, setMetric] = useState<AggregateMetric>('count')
  const [valueField, setValueField] = useState(() => numeric[0]?.name ?? '')
  const [bucket, setBucket] = useState<'day' | 'week' | 'month'>('month')
  const [filters, setFilters] = useState<QueryFilter[]>([])
  const [showFilters, setShowFilters] = useState(false)
  const [kind, setKind] = useChartKind('analytics-explorer')
  const [drill, setDrill] = useState<RecordsDrill | null>(null)
  const fieldView = resource.fields.find((f) => f.name === field)
  const isTime = fieldView ? TIME.has(fieldView.category) : false
  const { data, isLoading, isFetching, error } = useAggregate(resource.id, {
    field: field || null,
    bucket,
    search: '',
    filters,
    metric,
    valueField: metric === 'count' ? null : valueField,
  })
  const measured = metric !== 'count'
  const valueLabel = measured
    ? t(`ai.metric.${metric}`, {
        field: resource.fields.find((f) => f.name === valueField)?.label ?? '',
      })
    : t('charts.count')
  const value = useCallback(
    (b: { count: number; value?: number | null }) => (measured ? (b.value ?? 0) : b.count),
    [measured],
  )
  const label = useCallback(
    (key: string | number | boolean | null) =>
      key === null
        ? t('charts.empty')
        : data?.kind === 'time'
          ? formatDate(
              String(key),
              bucket === 'month' ? { month: 'long', year: 'numeric', timeZone: 'UTC' } : undefined,
            )
          : String(key),
    [data, bucket, t],
  )
  const build = useCallback(
    (tk: ChartTokens) => {
      if (!data) return {}
      if (data.kind === 'time') {
        return timeSeries(
          kind,
          tk,
          data.buckets.map((b) => String(b.key)),
          [{ name: valueLabel, values: data.buckets.map(value), color: tk.series[0] }],
          { ...ctx, stacked: false, granularity: bucket },
        )
      }
      return rankedBars(
        tk,
        data.buckets.map((b) => ({ label: label(b.key), value: value(b) })),
        { color: tk.series[0], rtl: ctx.rtl, name: valueLabel },
      )
    },
    [data, kind, ctx, bucket, valueLabel, value, label],
  )

  const openBucket = (index: number) => {
    if (!data || !field) return
    const b = data.buckets[index]
    if (!b) return
    setDrill({
      resourceId: resource.id,
      resourceLabel: resource.label,
      title: `${fieldView?.label ?? field}: ${label(b.key)}`,
      // The bucket plus the explorer's own filters.
      filters: [...filters, ...bucketFilters(field, b.key, data.kind === 'time', bucket)],
    })
  }

  if (groupable.length === 0) {
    return <EmptyState icon={<TableProperties />} title={t('analytics.notChartable')} />
  }
  const title = t('analytics.chartTitle', { measure: valueLabel, field: fieldView?.label ?? '' })

  return (
    <div className="space-y-4">
      <Card>
        <CardContent className="flex flex-wrap items-end gap-3">
          <label className="grid gap-1 text-xs font-medium">
            {t('analytics.groupBy')}
            <NativeSelect
              className="h-9 w-48"
              value={field}
              onChange={(e) => setField(e.target.value)}
            >
              {groupable.map((f) => (
                <option key={f.name} value={f.name}>
                  {f.label}
                </option>
              ))}
            </NativeSelect>
          </label>
          {isTime && (
            <label className="grid gap-1 text-xs font-medium">
              {t('analytics.bucket')}
              <NativeSelect
                className="h-9 w-32"
                value={bucket}
                onChange={(e) => setBucket(e.target.value as 'day' | 'week' | 'month')}
              >
                {(['day', 'week', 'month'] as const).map((b) => (
                  <option key={b} value={b}>
                    {t(`charts.bucket.${b}`)}
                  </option>
                ))}
              </NativeSelect>
            </label>
          )}
          <label className="grid gap-1 text-xs font-medium">
            {t('analytics.measure')}
            <NativeSelect
              className="h-9 w-36"
              value={metric}
              onChange={(e) => setMetric(e.target.value as AggregateMetric)}
            >
              {METRICS.filter((m) => m === 'count' || numeric.length > 0).map((m) => (
                <option key={m} value={m}>
                  {t(`analytics.metrics.${m}`)}
                </option>
              ))}
            </NativeSelect>
          </label>
          {measured && (
            <label className="grid gap-1 text-xs font-medium">
              {t('analytics.of')}
              <NativeSelect
                className="h-9 w-44"
                value={valueField}
                onChange={(e) => setValueField(e.target.value)}
              >
                {numeric.map((f) => (
                  <option key={f.name} value={f.name}>
                    {f.label}
                  </option>
                ))}
              </NativeSelect>
            </label>
          )}
          <Button
            variant={showFilters || filters.length ? 'secondary' : 'outline'}
            onClick={() => setShowFilters((v) => !v)}
          >
            <Filter /> {t('data.filters')}
            {filters.length > 0 && <Badge tone="primary">{filters.length}</Badge>}
          </Button>
          <div className="ms-auto flex gap-2">
            <Button asChild variant="ghost">
              <Link to={`/app/data/${resource.id}`}>
                <ExternalLink /> {t('analytics.openTable')}
              </Link>
            </Button>
            <Button asChild variant="outline">
              <Link to={`/app/data/${resource.id}?ask=1`}>
                <Sparkles /> {t('browser.askAI')}
              </Link>
            </Button>
          </div>
        </CardContent>
      </Card>
      {showFilters && (
        <FilterPanel fields={resource.fields} filters={filters} onApply={setFilters} />
      )}
      <ChartCard
        title={title}
        headline={data?.total}
        caption={t('charts.matching')}
        loading={isLoading}
        empty={!isLoading && Boolean(error || (data && data.buckets.length === 0))}
        kind={data?.kind === 'time' ? kind : undefined}
        onKindChange={setKind}
        table={
          data
            ? {
                columns: [fieldView?.label ?? '', valueLabel],
                rows: data.buckets.map((b) => [label(b.key), value(b)]),
                onRowClick: openBucket,
              }
            : undefined
        }
      >
        <EChart
          build={build}
          label={title}
          dimmed={isFetching}
          pointAxis={data?.kind === 'time' ? 'x' : 'y'}
          onPointClick={(i) =>
            // Ranked bars are drawn bottom-up.
            openBucket(data?.kind === 'time' ? i : (data?.buckets.length ?? 0) - 1 - i)
          }
          height={
            data?.kind === 'time' ? 300 : Math.max(160, (data?.buckets.length ?? 4) * 32 + 16)
          }
        />
      </ChartCard>
      <RecordsDialog drill={drill} onClose={() => setDrill(null)} />
    </div>
  )
}

export function AnalyticsPage() {
  const { t } = useTranslation()
  const { organization } = useActiveOrganization()
  const { data: cards = [], isLoading } = useDataOverview(organization?.id)
  const [chosen, setResourceId] = useState<string>('')
  const resourceId = chosen || cards[0]?.id || ''
  const { data: resource } = useResourceView(resourceId || undefined)

  const withTrend = cards.filter((c) => c.trend)
  const thisWeek = withTrend.reduce((n, c) => n + (c.trend?.this_week ?? 0), 0)
  const lastWeek = withTrend.reduce((n, c) => n + (c.trend?.last_week ?? 0), 0)
  const total = cards.reduce((n, c) => n + (c.record_count ?? 0), 0)
  const attention = cards.reduce(
    (n, c) => n + (c.status?.items.reduce((m, s) => m + s.count, 0) ?? 0),
    0,
  )

  return (
    <>
      <PageHeader title={t('analytics.title')} description={t('analytics.description')} />
      <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatTile
          icon={<Database />}
          label={t('analytics.kpi.records')}
          value={isLoading ? undefined : total}
          footer={t('analytics.kpi.acrossResources', { count: cards.length })}
        />
        <StatTile
          icon={<Activity />}
          label={t('analytics.kpi.newThisWeek')}
          value={isLoading ? undefined : thisWeek}
          delta={lastWeek ? ((thisWeek - lastWeek) / lastWeek) * 100 : null}
          deltaLabel={t('analytics.kpi.vsLastWeek')}
          points={sumPoints(withTrend.map((c) => c.trend?.points ?? []))}
        />
        <StatTile
          label={t('analytics.kpi.needsAttention')}
          value={isLoading ? undefined : attention}
          footer={t('analytics.kpi.attentionHint')}
        />
        <StatTile
          label={t('analytics.kpi.resources')}
          value={isLoading ? undefined : cards.length}
          footer={t('analytics.kpi.projects', {
            count: new Set(cards.map((c) => c.project_id)).size,
          })}
        />
      </div>

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <h2 className="font-semibold">{t('analytics.explore')}</h2>
        <NativeSelect
          aria-label={t('analytics.resource')}
          className="h-9 w-64"
          value={resourceId}
          onChange={(e) => setResourceId(e.target.value)}
        >
          {cards.map((c) => (
            <option key={c.id} value={c.id}>
              {c.project_name} · {c.label}
            </option>
          ))}
        </NativeSelect>
      </div>
      {isLoading || (resourceId && !resource) ? (
        <Skeleton className="h-80" />
      ) : resource ? (
        <Explorer key={resource.id} resource={resource} />
      ) : (
        <EmptyState icon={<Database />} title={t('data.noResources')} />
      )}
    </>
  )
}
