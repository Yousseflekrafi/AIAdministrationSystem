import {
  AlignLeft,
  BarChart3,
  CornerDownLeft,
  Filter,
  HeartHandshake,
  History as HistoryIcon,
  Loader2,
  PencilLine,
  RotateCcw,
  Sparkles,
  Table2,
  TriangleAlert,
  X,
} from 'lucide-react'
import { useCallback, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { rankedBars, timeSeries } from '@/components/charts/builders'
import { ChartCard } from '@/components/charts/chart-card'
import { useChartKind } from '@/components/charts/use-chart-kind'
import { EChart } from '@/components/charts/echart'
import type { ChartTokens } from '@/components/charts/tokens'
import { useChartContext } from '@/components/charts/use-chart-context'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { ErrorMessage } from '@/components/ui/error-message'
import { Textarea } from '@/components/ui/input'
import { Badge } from '@/components/ui/misc'
import { Cell } from '@/features/data/cell'
import { AnswerSummary } from './answer-summary'
import { bucketFilters } from '@/features/data/drill-filters'
import { RecordsDialog, type RecordsDrill } from '@/features/data/records-dialog'
import {
  type AIAnswer,
  type AIIntent,
  useAIHistory,
  useAIStatus,
  useAskAI,
} from '@/features/data/overview-api'
import { formatDate, formatDateTime, formatNumber, formatRelative } from '@/lib/format'
import type { CellValue, FieldView, QueryFilter, RecordItem, ResourceView } from '@/lib/types'
import { cn } from '@/lib/utils'

export interface AskApply {
  filters: QueryFilter[]
  sort: { field: string; direction: 'asc' | 'desc' } | null
}

export interface AskReview {
  record: RecordItem | null
  values: Record<string, CellValue>
}

interface Exchange {
  id: number
  question: string
  answer?: AIAnswer
  error?: unknown
}

const CATEGORICAL = /^(status|state|plan|country|category|type|kind|role|currency|method)$/i

function suggestions(resource: ResourceView, t: (k: string, o?: Record<string, string>) => string) {
  const label = resource.label.toLowerCase()
  const cat = resource.fields.find((f) => f.filterable && CATEGORICAL.test(f.name))
  const time = resource.fields.find(
    (f) => f.filterable && (f.category === 'date' || f.category === 'datetime'),
  )
  const result = [t('ai.suggest.latest', { resource: label })]
  if (cat)
    result.push(t('ai.suggest.perField', { resource: label, field: cat.label.toLowerCase() }))
  if (time) result.push(t('ai.suggest.overTime', { resource: label }))
  result.push(t('ai.suggest.howMany', { resource: label }))
  return result
}

function fieldLabel(resource: ResourceView, name: string | null): string {
  return resource.fields.find((f) => f.name === name)?.label ?? name ?? ''
}

function IntentChips({ intent, resource }: { intent: AIIntent; resource: ResourceView }) {
  const { t } = useTranslation()
  const chips: string[] = []
  for (const f of intent.filters) {
    const value = Array.isArray(f.value)
      ? f.value.join(', ')
      : f.value === undefined
        ? ''
        : String(f.value)
    chips.push(
      `${fieldLabel(resource, f.field)} ${t(`data.operators.${f.operator}`)} ${value}`.trim(),
    )
  }
  if (intent.group_by)
    chips.push(t('ai.chip.groupBy', { field: fieldLabel(resource, intent.group_by) }))
  if (intent.metric !== 'count' && intent.value_field)
    chips.push(t(`ai.metric.${intent.metric}`, { field: fieldLabel(resource, intent.value_field) }))
  for (const s of intent.sort)
    chips.push(
      t(s.direction === 'desc' ? 'ai.chip.sortDesc' : 'ai.chip.sortAsc', {
        field: fieldLabel(resource, s.field),
      }),
    )
  if (!intent.group_by && intent.intent === 'query')
    chips.push(t('ai.chip.limit', { count: intent.limit }))
  if (!chips.length) return null
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <span className="text-muted-foreground text-xs">{t('ai.understood')}</span>
      {chips.map((c, i) => (
        <Badge key={i} tone="primary" className="font-normal">
          {c}
        </Badge>
      ))}
    </div>
  )
}

function ResultsTable({
  resource,
  items,
  fields,
}: {
  resource: ResourceView
  items: RecordItem[]
  fields: string[]
}) {
  const shown = (fields.length ? fields : resource.fields.map((f) => f.name))
    .map((n) => resource.fields.find((f) => f.name === n))
    .filter((f): f is FieldView => Boolean(f))
  return (
    <div className="max-h-80 overflow-auto rounded-lg border">
      <table className="w-full text-sm">
        <thead className="bg-muted/50 text-muted-foreground sticky top-0 text-xs">
          <tr>
            {shown.map((f) => (
              <th key={f.name} className="px-3 py-2 text-start font-medium whitespace-nowrap">
                {f.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y">
          {items.map((item, i) => (
            <tr key={item.id ?? i}>
              {shown.map((f) => (
                <td key={f.name} className="px-3 py-1.5">
                  <Cell field={f} value={item.values[f.name] ?? null} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function AggregateChart({ answer, resource }: { answer: AIAnswer; resource: ResourceView }) {
  const { t } = useTranslation()
  const ctx = useChartContext()
  const [kind, setKind] = useChartKind('ai-answer')
  const [drill, setDrill] = useState<RecordsDrill | null>(null)
  const agg = answer.aggregate
  const measure = agg && agg.metric !== 'count'
  const valueOf = useCallback(
    (b: { count: number; value: number | null }) => (measure ? (b.value ?? 0) : b.count),
    [measure],
  )
  const title = agg
    ? measure
      ? t(`ai.metric.${agg.metric}`, { field: fieldLabel(resource, agg.value_field) })
      : t('ai.countBy', { field: fieldLabel(resource, agg.field) })
    : ''
  const build = useCallback(
    (tk: ChartTokens) => {
      if (!agg) return {}
      if (agg.kind === 'time') {
        return timeSeries(
          kind,
          tk,
          agg.buckets.map((b) => String(b.key)),
          [{ name: title, values: agg.buckets.map(valueOf), color: tk.series[0] }],
          {
            ...ctx,
            stacked: false,
            granularity: (agg.bucket ?? 'month') as 'day' | 'week' | 'month',
          },
        )
      }
      return rankedBars(
        tk,
        agg.buckets.map((b) => ({
          label: b.key === null ? t('charts.empty') : String(b.key),
          value: valueOf(b),
        })),
        { color: tk.series[0], rtl: ctx.rtl, name: title },
      )
    },
    [agg, kind, ctx, title, valueOf, t],
  )
  if (!agg) return null
  const label = (key: string | number | boolean | null) =>
    key === null ? t('charts.empty') : agg.kind === 'time' ? formatDate(String(key)) : String(key)
  const openBucket = (index: number) => {
    const b = agg.buckets[index]
    if (!b) return
    setDrill({
      resourceId: resource.id,
      resourceLabel: resource.label,
      title: `${fieldLabel(resource, agg.field)}: ${label(b.key)}`,
      filters: [
        ...(answer.intent?.filters ?? []),
        ...bucketFilters(
          agg.field,
          b.key,
          agg.kind === 'time',
          (agg.bucket ?? 'month') as 'day' | 'week' | 'month',
        ),
      ],
    })
  }
  return (
    <ChartCard
      title={title}
      headline={agg.total}
      caption={t('charts.matching')}
      empty={agg.buckets.length === 0}
      kind={agg.kind === 'time' ? kind : undefined}
      onKindChange={setKind}
      table={{
        columns: [fieldLabel(resource, agg.field), measure ? title : t('charts.count')],
        rows: agg.buckets.map((b) => [label(b.key), valueOf(b)]),
        onRowClick: openBucket,
      }}
    >
      <EChart
        build={build}
        label={title}
        height={agg.kind === 'time' ? 240 : Math.max(120, agg.buckets.length * 30 + 16)}
        pointAxis={agg.kind === 'time' ? 'x' : 'y'}
        onPointClick={(i) => openBucket(agg.kind === 'time' ? i : agg.buckets.length - 1 - i)}
      />
      <RecordsDialog drill={drill} onClose={() => setDrill(null)} />
    </ChartCard>
  )
}

const VIEW_KEY = 'aap-ai-view'

/** Text summary or table/chart, remembered per browser (storage may be unavailable). */
function useAnswerView(): ['text' | 'data', (v: 'text' | 'data') => void] {
  const [view, setView] = useState<'text' | 'data'>(() => {
    try {
      return localStorage.getItem(VIEW_KEY) === 'data' ? 'data' : 'text'
    } catch {
      return 'text'
    }
  })
  return [
    view,
    (v) => {
      setView(v)
      try {
        localStorage.setItem(VIEW_KEY, v)
      } catch {
        // Private mode: keep the choice for this session only.
      }
    },
  ]
}

function Answer({
  answer,
  resource,
  onApply,
  onReview,
}: {
  answer: AIAnswer
  resource: ResourceView
  onApply: (apply: AskApply) => void
  onReview: (review: AskReview) => void
}) {
  const { t } = useTranslation()
  const [view, setView] = useAnswerView()
  const intent = answer.intent
  if (answer.kind === 'care') {
    return (
      <div
        className="border-primary/30 bg-primary/5 flex gap-3 rounded-xl border p-4 text-sm"
        role="status"
      >
        <HeartHandshake className="text-primary mt-0.5 size-5 shrink-0" aria-hidden />
        <div className="space-y-1.5">
          <p className="font-semibold">{t('ai.care.title')}</p>
          <p>{t('ai.care.body')}</p>
          <p className="text-muted-foreground">{t('ai.care.help')}</p>
        </div>
      </div>
    )
  }
  if (answer.kind === 'unsupported' || answer.kind === 'refused') {
    return (
      <div
        className={cn(
          'flex gap-2 rounded-lg px-3 py-2.5 text-sm',
          answer.kind === 'refused' ? 'bg-destructive/10 text-destructive' : 'bg-muted',
        )}
      >
        <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
        <div>
          <p className="font-medium">
            {answer.kind === 'refused' ? t('ai.refused') : t('ai.unsupported')}
          </p>
          {answer.message && <p className="opacity-90">{answer.message}</p>}
        </div>
      </div>
    )
  }
  const proposal = answer.proposal
  const apply =
    intent && (intent.filters.length > 0 || intent.sort.length > 0) ? (
      <Button
        size="sm"
        variant="outline"
        onClick={() =>
          onApply({
            filters: intent.filters,
            sort: intent.sort[0]
              ? { field: intent.sort[0].field, direction: intent.sort[0].direction }
              : null,
          })
        }
      >
        <Filter /> {t('ai.applyToTable')}
      </Button>
    ) : null

  const hasData = answer.kind === 'records' || answer.kind === 'aggregate'
  return (
    <div className="space-y-3">
      {intent && <IntentChips intent={intent} resource={resource} />}
      {hasData && (
        <div
          role="radiogroup"
          aria-label={t('ai.view.label')}
          className="bg-muted inline-flex rounded-lg p-0.5"
        >
          {(['text', 'data'] as const).map((v) => (
            <button
              key={v}
              type="button"
              role="radio"
              aria-checked={view === v}
              onClick={() => setView(v)}
              className={cn(
                'flex items-center gap-1.5 rounded-md px-3 py-1 text-xs font-medium',
                view === v
                  ? 'bg-background shadow-xs'
                  : 'text-muted-foreground hover:text-foreground',
              )}
            >
              {v === 'text' ? (
                <AlignLeft className="size-3.5" />
              ) : answer.kind === 'aggregate' ? (
                <BarChart3 className="size-3.5" />
              ) : (
                <Table2 className="size-3.5" />
              )}
              {v === 'text'
                ? t('ai.view.text')
                : answer.kind === 'aggregate'
                  ? t('ai.view.chart')
                  : t('ai.view.table')}
            </button>
          ))}
        </div>
      )}
      {hasData && view === 'text' && <AnswerSummary answer={answer} resource={resource} />}
      {answer.kind === 'records' && answer.records && view === 'data' && (
        <>
          <p className="text-sm">
            {t('ai.matching', {
              count: answer.records.total,
              shown: answer.records.items.length,
              total: formatNumber(answer.records.total),
            })}
          </p>
          {answer.records.items.length > 0 && (
            <ResultsTable resource={resource} items={answer.records.items} fields={answer.fields} />
          )}
        </>
      )}
      {answer.kind === 'aggregate' && view === 'data' && (
        <AggregateChart answer={answer} resource={resource} />
      )}
      {hasData && apply}
      {answer.kind === 'proposal' && proposal && (
        <div className="space-y-3 rounded-lg border border-dashed p-3">
          <p className="text-sm font-medium">
            {t(`ai.proposal.${proposal.operation}`, {
              count: proposal.total_matches,
            })}
          </p>
          {Object.keys(proposal.values).length > 0 && (
            <ul className="text-sm">
              {Object.entries(proposal.values).map(([k, v]) => (
                <li key={k}>
                  <span className="text-muted-foreground">{fieldLabel(resource, k)}:</span>{' '}
                  <span className="font-medium">{v === null ? '—' : String(v)}</span>
                </li>
              ))}
            </ul>
          )}
          {proposal.matches.length > 0 && (
            <ResultsTable resource={resource} items={proposal.matches} fields={[]} />
          )}
          <p className="text-muted-foreground text-xs">{t('ai.neverExecuted')}</p>
          <div className="flex flex-wrap gap-2">
            {proposal.operation === 'POST' && (
              <Button size="sm" onClick={() => onReview({ record: null, values: proposal.values })}>
                <PencilLine /> {t('ai.reviewCreate')}
              </Button>
            )}
            {proposal.operation === 'PUT' && proposal.matches.length === 1 && (
              <Button
                size="sm"
                onClick={() =>
                  onReview({
                    record: proposal.matches[0] ?? null,
                    values: proposal.values,
                  })
                }
              >
                <PencilLine /> {t('ai.reviewEdit')}
              </Button>
            )}
            {proposal.operation !== 'POST' && apply}
          </div>
        </div>
      )}
    </div>
  )
}

/** Ask anything about one resource. Answers stay inside the user's permissions. */
export function AskPanel({
  resource,
  onApply,
  onReview,
  onClose,
}: {
  resource: ResourceView
  onApply: (apply: AskApply) => void
  onReview: (review: AskReview) => void
  onClose?: () => void
}) {
  const { t } = useTranslation()
  const [question, setQuestion] = useState('')
  const [history, setHistory] = useState<Exchange[]>([])
  const [conversationId, setConversationId] = useState<string | null>(null)
  const ask = useAskAI(resource.id)
  const status = useAIStatus()
  const earlier = useAIHistory(resource.id)
  const [showEarlier, setShowEarlier] = useState(false)
  const examples = useMemo(() => suggestions(resource, t), [resource, t])

  const submit = (text: string, fresh = false) => {
    const q = text.trim()
    if (q.length < 2 || ask.isPending) return
    const id = Date.now()
    setHistory((h) => [{ id, question: q }, ...h].slice(0, 10))
    setQuestion('')
    ask.mutate(
      { question: q, conversationId, fresh },
      {
        onSuccess: (answer) => {
          if (answer.conversation_id) setConversationId(answer.conversation_id)
          setHistory((h) => h.map((x) => (x.id === id ? { ...x, answer } : x)))
        },
        onError: (error) => setHistory((h) => h.map((x) => (x.id === id ? { ...x, error } : x))),
      },
    )
  }

  return (
    <Card className="border-primary/30 from-accent/40 mb-4 bg-gradient-to-b to-transparent p-4">
      <div className="mb-3 flex items-center gap-2">
        <span className="bg-primary text-primary-foreground grid size-7 place-items-center rounded-md">
          <Sparkles className="size-4" aria-hidden />
        </span>
        <h2 className="font-semibold">{t('ai.askAbout', { resource: resource.label })}</h2>
        {status.data && !status.data.available && (
          <Badge tone="warning" className="ms-2">
            {t('ai.offline')}
          </Badge>
        )}
        {onClose && (
          <Button
            variant="ghost"
            size="icon"
            className="ms-auto size-8"
            aria-label={t('common.close')}
            onClick={onClose}
          >
            <X />
          </Button>
        )}
      </div>
      <form
        className="space-y-2"
        onSubmit={(e) => {
          e.preventDefault()
          submit(question)
        }}
      >
        <Textarea
          rows={3}
          autoFocus
          value={question}
          maxLength={1000}
          aria-label={t('ai.askAbout', { resource: resource.label })}
          placeholder={t('ai.placeholder', { resource: resource.label.toLowerCase() })}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
              e.preventDefault()
              submit(question)
            }
          }}
        />
        <div className="flex flex-wrap items-center gap-2">
          {examples.map((example) => (
            <button
              key={example}
              type="button"
              onClick={() => submit(example)}
              className="text-muted-foreground hover:text-foreground hover:border-primary/40 bg-background rounded-full border px-2.5 py-1 text-xs transition-colors"
            >
              {example}
            </button>
          ))}
          <Button
            type="submit"
            size="sm"
            className="ms-auto"
            loading={ask.isPending}
            disabled={question.trim().length < 2}
          >
            {!ask.isPending && <CornerDownLeft />} {t('ai.ask')}
          </Button>
        </div>
        <p className="text-muted-foreground text-xs">{t('ai.privacy')}</p>
      </form>

      {(earlier.data?.length ?? 0) > 0 && (
        <div className="mt-3">
          <button
            type="button"
            className="text-muted-foreground hover:text-foreground flex items-center gap-1.5 text-xs"
            aria-expanded={showEarlier}
            onClick={() => setShowEarlier((v) => !v)}
          >
            <HistoryIcon className="size-3.5" aria-hidden />
            {t('ai.earlier', { count: earlier.data?.length ?? 0 })}
          </button>
          {showEarlier && (
            <ul className="mt-2 divide-y rounded-lg border">
              {earlier.data?.map((item) => (
                <li key={item.id} className="flex items-start gap-3 px-3 py-2 text-sm">
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-medium">{item.question}</p>
                    <p className="text-muted-foreground truncate text-xs">
                      <span title={formatDateTime(item.created_at)}>
                        {formatRelative(item.created_at)}
                      </span>
                      {item.result_summary && ` · ${item.result_summary}`}
                    </p>
                  </div>
                  <Button
                    size="sm"
                    variant="ghost"
                    className="h-7 px-2 text-xs"
                    onClick={() => submit(item.question)}
                  >
                    <RotateCcw /> {t('ai.askAgain')}
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {history.length > 0 && (
        <ol className="mt-4 space-y-4 border-t pt-4">
          {history.map((x) => (
            <li key={x.id} className="space-y-2">
              <p className="text-sm font-medium">“{x.question}”</p>
              {x.error ? (
                <ErrorMessage error={x.error} />
              ) : x.answer ? (
                <>
                  {x.answer.from_cache && (
                    <p className="text-muted-foreground flex flex-wrap items-center gap-2 text-xs">
                      <Badge tone="success">{t('ai.saved.badge')}</Badge>
                      {t('ai.saved.hint')}
                      <button
                        type="button"
                        className="text-primary underline-offset-2 hover:underline"
                        onClick={() => submit(x.question, true)}
                      >
                        {t('ai.saved.refresh')}
                      </button>
                    </p>
                  )}
                  <Answer
                    answer={x.answer}
                    resource={resource}
                    onApply={onApply}
                    onReview={onReview}
                  />
                </>
              ) : (
                <p className="text-muted-foreground flex items-center gap-2 text-sm">
                  <Loader2 className="size-4 animate-spin" aria-hidden /> {t('ai.thinking')}
                </p>
              )}
            </li>
          ))}
        </ol>
      )}
    </Card>
  )
}
