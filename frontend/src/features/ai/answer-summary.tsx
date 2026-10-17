import { MessageSquareQuote } from 'lucide-react'
import type { ReactNode } from 'react'
import { Trans, useTranslation } from 'react-i18next'

import { useChartTokens } from '@/components/charts/use-chart-tokens'
import type { AIAnswer } from '@/features/data/overview-api'
import { formatDate, formatNumber } from '@/lib/format'
import type { CellValue, ResourceView } from '@/lib/types'

const TOP = 5
const RECORD_LINES = 5

/** Emphasis used inside the summary sentences: the numbers and names that matter. */
const EMPHASIS = {
  b: <strong className="text-primary font-semibold tabular-nums" />,
}

function label(resource: ResourceView, name: string | null): string {
  return resource.fields.find((f) => f.name === name)?.label ?? name ?? ''
}

function show(value: CellValue | undefined): string {
  if (value === null || value === undefined || value === '') return '—'
  if (typeof value === 'boolean') return value ? '✓' : '✗'
  if (typeof value === 'number') return formatNumber(value)
  if (typeof value === 'object') return JSON.stringify(value)
  return value
}

function Card({ children }: { children: ReactNode }) {
  const { t } = useTranslation()
  return (
    <section
      aria-label={t('ai.summary.title')}
      className="border-primary/25 from-primary/10 via-primary/5 border-s-primary rounded-xl border border-s-4 bg-gradient-to-br to-transparent p-4 text-sm leading-relaxed"
    >
      <p className="text-primary mb-2 flex items-center gap-1.5 text-xs font-semibold tracking-wide uppercase">
        <MessageSquareQuote className="size-3.5" aria-hidden /> {t('ai.summary.title')}
      </p>
      <div className="space-y-2">{children}</div>
    </section>
  )
}

function Filters({ answer, resource }: { answer: AIAnswer; resource: ResourceView }) {
  const { t } = useTranslation()
  const intent = answer.intent
  if (!intent) return null
  const parts = intent.filters.map((f) => {
    const value = Array.isArray(f.value)
      ? f.value.join(', ')
      : f.value === undefined
        ? ''
        : String(f.value)
    return `${label(resource, f.field)} ${t(`data.operators.${f.operator}`)} ${value}`.trim()
  })
  const sort = intent.sort[0]
  return (
    <>
      {parts.length > 0 && (
        <p>
          <Trans
            i18nKey="ai.summary.filters"
            values={{ list: parts.join(' · ') }}
            components={EMPHASIS}
          />
        </p>
      )}
      {sort && (
        <p className="text-muted-foreground">
          {t(sort.direction === 'desc' ? 'ai.summary.sortDesc' : 'ai.summary.sortAsc', {
            field: label(resource, sort.field),
          })}
        </p>
      )}
    </>
  )
}

function RecordsSummary({ answer, resource }: { answer: AIAnswer; resource: ResourceView }) {
  const records = answer.records
  if (!records) return null
  // Describe each record by its first few visible fields, in the answer's order.
  const fields = (answer.fields.length ? answer.fields : resource.fields.map((f) => f.name))
    .filter((n) => resource.fields.some((f) => f.name === n && n !== resource.primary_key))
    .slice(0, 3)
  return (
    <Card>
      <p>
        <Trans
          i18nKey={records.total === 0 ? 'ai.summary.noRecords' : 'ai.summary.records'}
          values={{
            total: formatNumber(records.total),
            shown: formatNumber(records.items.length),
            resource: resource.label.toLowerCase(),
          }}
          components={EMPHASIS}
        />
      </p>
      <Filters answer={answer} resource={resource} />
      {records.items.length > 0 && (
        <ol className="space-y-1">
          {records.items.slice(0, RECORD_LINES).map((item, i) => (
            <li key={item.id ?? i} className="flex gap-2">
              <span className="bg-primary text-primary-foreground flex size-5 shrink-0 items-center justify-center rounded-full text-[11px] font-semibold">
                {i + 1}
              </span>
              <span>
                {fields.map((f, j) => (
                  <span key={f}>
                    {j > 0 && <span className="text-muted-foreground"> · </span>}
                    <span className={j === 0 ? 'font-medium' : ''}>{show(item.values[f])}</span>
                  </span>
                ))}
              </span>
            </li>
          ))}
        </ol>
      )}
    </Card>
  )
}

function AggregateSummary({ answer, resource }: { answer: AIAnswer; resource: ResourceView }) {
  const { t } = useTranslation()
  const tokens = useChartTokens()
  const agg = answer.aggregate
  if (!agg) return null
  const measured = agg.metric !== 'count'
  const valueOf = (b: { count: number; value: number | null }) =>
    measured ? (b.value ?? 0) : b.count
  const keyLabel = (key: string | number | boolean | null) =>
    key === null
      ? t('charts.empty')
      : agg.kind === 'time'
        ? formatDate(
            String(key),
            agg.bucket === 'month'
              ? { month: 'long', year: 'numeric', timeZone: 'UTC' }
              : { timeZone: 'UTC' },
          )
        : String(key)
  const measure = measured
    ? t(`ai.metric.${agg.metric}`, { field: label(resource, agg.value_field) })
    : t('charts.count')
  const buckets = agg.buckets
  if (buckets.length === 0) {
    return (
      <Card>
        <p>{t('ai.summary.empty')}</p>
      </Card>
    )
  }

  if (agg.kind === 'time') {
    const values = buckets.map(valueOf)
    const peakIndex = values.indexOf(Math.max(...values))
    const last = values[values.length - 1] ?? 0
    const previous = values.length > 1 ? (values[values.length - 2] ?? 0) : null
    const change =
      previous && previous !== 0 ? Math.round(((last - previous) / previous) * 100) : null
    return (
      <Card>
        <p>
          <Trans
            i18nKey={measured ? 'ai.summary.timeMeasure' : 'ai.summary.time'}
            values={{
              from: keyLabel(buckets[0]?.key ?? null),
              to: keyLabel(buckets[buckets.length - 1]?.key ?? null),
              total: formatNumber(agg.total),
              resource: resource.label.toLowerCase(),
              measure,
            }}
            components={EMPHASIS}
          />
        </p>
        <p>
          <Trans
            i18nKey="ai.summary.peak"
            values={{
              peak: keyLabel(buckets[peakIndex]?.key ?? null),
              value: formatNumber(values[peakIndex] ?? 0),
            }}
            components={EMPHASIS}
          />{' '}
          {change !== null && (
            <span
              className={change >= 0 ? 'text-success font-medium' : 'text-destructive font-medium'}
            >
              {t('ai.summary.change', {
                last: keyLabel(buckets[buckets.length - 1]?.key ?? null),
                change: `${change >= 0 ? '+' : ''}${change}%`,
              })}
            </span>
          )}
        </p>
        <Filters answer={answer} resource={resource} />
      </Card>
    )
  }

  const ranked = [...buckets].sort((a, b) => valueOf(b) - valueOf(a))
  const sum = ranked.reduce((n, b) => n + valueOf(b), 0) || 1
  const top = ranked[0]
  const max = top ? valueOf(top) || 1 : 1
  return (
    <Card>
      <p>
        <Trans
          i18nKey={measured ? 'ai.summary.categoryMeasure' : 'ai.summary.category'}
          values={{
            total: formatNumber(agg.total),
            resource: resource.label.toLowerCase(),
            field: label(resource, agg.field),
            groups: formatNumber(buckets.length),
            measure,
          }}
          components={EMPHASIS}
        />
      </p>
      {top && (
        <p>
          <Trans
            i18nKey="ai.summary.leader"
            values={{
              name: keyLabel(top.key),
              value: formatNumber(valueOf(top)),
              pct: measured ? '' : ` (${Math.round((valueOf(top) / sum) * 100)}%)`,
            }}
            components={EMPHASIS}
          />
        </p>
      )}
      <ol className="space-y-1.5">
        {ranked.slice(0, TOP).map((b, i) => (
          <li
            key={String(b.key)}
            className="grid grid-cols-[1.25rem_minmax(6rem,auto)_1fr_auto] items-center gap-2"
          >
            <span
              className="flex size-5 items-center justify-center rounded-full text-[11px] font-semibold text-white"
              style={{ background: i === 0 ? tokens.series[0] : tokens.series[1] }}
            >
              {i + 1}
            </span>
            <span className="truncate font-medium">{keyLabel(b.key)}</span>
            <span className="bg-muted h-2 overflow-hidden rounded-full" aria-hidden>
              <span
                className="block h-full rounded-full"
                style={{
                  width: `${Math.max(4, (valueOf(b) / max) * 100)}%`,
                  background: i === 0 ? tokens.series[0] : tokens.series[1],
                }}
              />
            </span>
            <span className="tabular-nums">
              <strong className="text-primary">{formatNumber(valueOf(b))}</strong>
              {!measured && (
                <span className="text-muted-foreground">
                  {' '}
                  · {Math.round((valueOf(b) / sum) * 100)}%
                </span>
              )}
            </span>
          </li>
        ))}
      </ol>
      {ranked.length > TOP && (
        <p className="text-muted-foreground text-xs">
          {t('ai.summary.more', { count: ranked.length - TOP })}
        </p>
      )}
      <Filters answer={answer} resource={resource} />
    </Card>
  )
}

/**
 * The answer in words: highlighted sentences and an ordered list, computed from the
 * returned data (never written by the model, so it cannot contradict the numbers).
 */
export function AnswerSummary({ answer, resource }: { answer: AIAnswer; resource: ResourceView }) {
  if (answer.kind === 'records') return <RecordsSummary answer={answer} resource={resource} />
  if (answer.kind === 'aggregate') return <AggregateSummary answer={answer} resource={resource} />
  return null
}
