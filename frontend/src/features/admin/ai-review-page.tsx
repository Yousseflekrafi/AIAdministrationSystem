import {
  ArrowRight,
  Bot,
  Building2,
  CheckCheck,
  Flag,
  HeartPulse,
  MessageSquareWarning,
  ShieldAlert,
  Sparkles,
  TriangleAlert,
  User,
  X,
} from 'lucide-react'
import { useCallback, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'
import { toast } from 'sonner'

import type { ChartTokens } from '@/components/charts/tokens'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { CopyButton } from '@/components/ui/copy-button'
import { ErrorMessage } from '@/components/ui/error-message'
import { NativeSelect, Textarea } from '@/components/ui/input'
import { Badge, EmptyState, PageHeader, Skeleton } from '@/components/ui/misc'
import { StatTile } from '@/components/ui/stat-tile'
import { FilterInput } from '@/components/ui/toolbar'
import { RankedChart, StackedDailyChart } from '@/features/analytics/charts'
import { formatDate, formatDateTime, formatNumber, formatRelative } from '@/lib/format'
import { cn } from '@/lib/utils'

import {
  type AIInteractionRow,
  type AIReviewStatus,
  type AISeverity,
  useAdminCan,
  useAIConversation,
  useAIInteraction,
  useAIInteractions,
  useAIReviewStats,
  useReviewAI,
} from './api'

const AI_FLAGS = [
  'self_harm',
  'violence',
  'prompt_injection',
  'credentials',
  'sql_injection',
  'abuse',
  'sexual',
  'out_of_bounds',
] as const
const SEVERITIES = ['critical', 'high', 'medium', 'low'] as const
const REVIEW: AIReviewStatus[] = ['open', 'reviewed', 'dismissed', 'escalated']

const SEVERITY_TONE: Record<AISeverity, 'destructive' | 'warning' | 'neutral'> = {
  critical: 'destructive',
  high: 'destructive',
  medium: 'warning',
  low: 'neutral',
  none: 'neutral',
}
const REVIEW_TONE: Record<AIReviewStatus, 'warning' | 'success' | 'neutral' | 'destructive'> = {
  open: 'warning',
  reviewed: 'success',
  dismissed: 'neutral',
  escalated: 'destructive',
}

function SeverityBadge({ severity }: { severity: AISeverity }) {
  const { t } = useTranslation()
  if (severity === 'none') return null
  return (
    <Badge tone={SEVERITY_TONE[severity]} className="gap-1">
      {severity === 'critical' && <HeartPulse className="size-3" aria-hidden />}
      {t(`aiReview.severity.${severity}`)}
    </Badge>
  )
}

function actorLabel(row: AIInteractionRow, t: (key: string) => string) {
  return row.actor_name ?? (row.actor_kind === 'embed' ? t('aiReview.embedVisitor') : '—')
}

function InteractionRow({
  row,
  active,
  onSelect,
}: {
  row: AIInteractionRow
  active: boolean
  onSelect: () => void
}) {
  const { t } = useTranslation()
  return (
    <button
      type="button"
      onClick={onSelect}
      aria-current={active || undefined}
      className={cn(
        'flex w-full flex-col gap-1 border-b px-4 py-3 text-start transition-colors last:border-b-0',
        active ? 'bg-accent' : 'hover:bg-accent/50',
      )}
    >
      <span className="flex items-center gap-2">
        <span className="min-w-0 flex-1 truncate text-sm font-medium">
          {actorLabel(row, t)}
          {row.organization_name && (
            <span className="text-muted-foreground font-normal"> · {row.organization_name}</span>
          )}
        </span>
        <span
          className="text-muted-foreground shrink-0 text-xs"
          title={formatDateTime(row.created_at)}
        >
          {formatRelative(row.created_at)}
        </span>
      </span>
      <span className="line-clamp-2 text-sm">{row.question}</span>
      <span className="flex flex-wrap gap-1.5">
        <SeverityBadge severity={row.severity} />
        {row.flags.map((f) => (
          <Badge key={f} className="font-normal">
            {t(`aiReview.flags.${f}`)}
          </Badge>
        ))}
        {row.review_status && (
          <Badge tone={REVIEW_TONE[row.review_status]} className="font-normal">
            {t(`aiReview.review.${row.review_status}`)}
          </Badge>
        )}
        <span className="text-muted-foreground text-xs">{row.resource_label}</span>
      </span>
    </button>
  )
}

function ReviewBox({ row }: { row: AIInteractionRow }) {
  const { t } = useTranslation()
  const review = useReviewAI()
  const [note, setNote] = useState(row.review_note ?? '')
  const save = (status: AIReviewStatus) =>
    review.mutate(
      { id: row.id, review_status: status, note: note.trim() || undefined },
      { onSuccess: () => toast.success(t(`aiReview.saved.${status}`)) },
    )
  return (
    <div className="space-y-2 border-t p-4">
      <ErrorMessage error={review.error} />
      {row.reviewed_at && (
        <p className="text-muted-foreground text-xs">
          {t('aiReview.reviewedBy', {
            name: row.reviewed_by_name ?? '—',
            time: formatDateTime(row.reviewed_at),
          })}
        </p>
      )}
      <Textarea
        rows={2}
        maxLength={2000}
        value={note}
        aria-label={t('aiReview.note')}
        placeholder={t('aiReview.notePlaceholder')}
        onChange={(e) => setNote(e.target.value)}
      />
      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" loading={review.isPending} onClick={() => save('reviewed')}>
          <CheckCheck /> {t('aiReview.markReviewed')}
        </Button>
        <Button size="sm" variant="outline" onClick={() => save('dismissed')}>
          <X /> {t('aiReview.dismiss')}
        </Button>
        <Button size="sm" variant="destructive" onClick={() => save('escalated')}>
          <TriangleAlert /> {t('aiReview.escalate')}
        </Button>
        <p className="text-muted-foreground ms-auto text-xs">{t('aiReview.noteHint')}</p>
      </div>
    </div>
  )
}

function Detail({ id }: { id: string }) {
  const { t } = useTranslation()
  const { data: row, isLoading, error } = useAIInteraction(id)
  // Platform developers read conversations; only the super admin reviews them.
  const canReview = useAdminCan('platform.ai.review')
  const thread = useAIConversation(row?.conversation_id ?? null)
  if (isLoading) return <Skeleton className="m-5 h-96" />
  if (error || !row) return <ErrorMessage error={error} className="m-5" />
  const items = thread.data ?? [row]
  return (
    <div className="flex h-full flex-col">
      <div className="flex flex-wrap items-start gap-3 border-b p-5">
        <div className="min-w-0 flex-1 space-y-1">
          <h2 className="flex items-center gap-2 text-lg font-semibold">
            <User className="text-muted-foreground size-4" aria-hidden />
            {actorLabel(row, t)}
            <Badge className="font-normal">{t(`aiReview.actor.${row.actor_kind}`)}</Badge>
          </h2>
          {row.actor_email && (
            <p className="text-muted-foreground flex items-center gap-1 text-sm">
              <a href={`mailto:${row.actor_email}`} className="truncate hover:underline">
                {row.actor_email}
              </a>
              <CopyButton value={row.actor_email} label={t('admin.dayUsers.copyEmail')} />
            </p>
          )}
          {row.organization_name && (
            <p className="text-muted-foreground flex items-center gap-1 text-sm">
              <Building2 className="size-3.5" aria-hidden />
              {row.organization_id ? (
                <Link
                  to={`/admin/organizations/${row.organization_id}`}
                  className="hover:underline"
                >
                  {row.organization_name}
                </Link>
              ) : (
                row.organization_name
              )}
              <span>· {row.resource_label}</span>
            </p>
          )}
        </div>
        {row.actor_user_id && (
          <Button size="sm" variant="outline" asChild>
            <Link to={`/admin/users/${row.actor_user_id}`}>
              {t('aiReview.openUser')} <ArrowRight className="rtl:rotate-180" />
            </Link>
          </Button>
        )}
      </div>
      <ol className="flex-1 space-y-4 overflow-y-auto p-5" aria-label={t('aiReview.thread')}>
        {items.map((item) => (
          <li
            key={item.id}
            className={cn(
              'space-y-2 rounded-lg p-2',
              item.id === row.id && 'ring-primary/50 ring-2',
            )}
          >
            <p className="text-muted-foreground flex flex-wrap items-center gap-1.5 text-xs">
              {formatDateTime(item.created_at)}
              <SeverityBadge severity={item.severity} />
              {item.flags.map((f) => (
                <Badge key={f} className="font-normal">
                  {t(`aiReview.flags.${f}`)}
                </Badge>
              ))}
            </p>
            <div className="bg-muted/60 rounded-xl rounded-ss-sm p-3 text-sm whitespace-pre-wrap">
              {item.question}
            </div>
            <div className="bg-primary/10 ms-8 flex gap-2 rounded-xl rounded-se-sm p-3 text-sm">
              <Bot className="text-muted-foreground mt-0.5 size-4 shrink-0" aria-hidden />
              <div className="min-w-0 space-y-1">
                <p>
                  {t(`aiReview.result.${item.result_kind}`, {
                    defaultValue: item.result_kind,
                  })}
                  {item.result_summary && (
                    <span className="text-muted-foreground"> — {item.result_summary}</span>
                  )}
                </p>
                <p className="text-muted-foreground flex flex-wrap items-center gap-1.5 text-xs">
                  {item.from_cache && <Badge tone="success">{t('ai.saved.badge')}</Badge>}
                  {[
                    item.from_cache ? null : item.model,
                    !item.from_cache && item.latency_ms !== null
                      ? t('aiReview.latency', { ms: formatNumber(Math.round(item.latency_ms)) })
                      : null,
                    t(`audit.statuses.${item.status}`, { defaultValue: item.status }),
                    (item.input_tokens ?? 0) + (item.output_tokens ?? 0) > 0
                      ? t('documents.tokens', {
                          count: (item.input_tokens ?? 0) + (item.output_tokens ?? 0),
                        })
                      : null,
                  ]
                    .filter(Boolean)
                    .join(' · ')}
                </p>
                {item.intent && (
                  <details className="text-xs">
                    <summary className="text-primary cursor-pointer select-none">
                      {t('documents.modelResponse')}
                    </summary>
                    <pre className="bg-background mt-1 max-h-60 overflow-auto rounded-md border p-2 text-[11px] leading-relaxed">
                      {JSON.stringify(item.intent, null, 2)}
                    </pre>
                  </details>
                )}
              </div>
            </div>
          </li>
        ))}
      </ol>
      {canReview && <ReviewBox key={row.id + (row.reviewed_at ?? '')} row={row} />}
    </div>
  )
}

/** Super admin: every Ask AI question, with safety flags, threads and a review workflow. */
export function AIReviewPage() {
  const { t } = useTranslation()
  const [params, setParams] = useSearchParams()
  const stats = useAIReviewStats()
  const [show, setShow] = useState<'flagged' | 'all'>(params.get('interaction') ? 'all' : 'flagged')
  const [severity, setSeverity] = useState('')
  const [flag, setFlag] = useState('')
  const [reviewStatus, setReviewStatus] = useState('')
  const [result, setResult] = useState('')
  const [search, setSearch] = useState('')
  const [day, setDay] = useState<string | null>(null)
  const { data, isLoading, error } = useAIInteractions({
    day: day ?? undefined,
    flagged: show === 'flagged' ? true : undefined,
    severity: severity || undefined,
    flag: flag || undefined,
    review_status: reviewStatus || undefined,
    result: result || undefined,
    search: search.trim() || undefined,
  })
  const s = stats.data
  const selected = params.get('interaction')
  const activeId = selected ?? data?.items[0]?.id ?? null
  const select = (id: string) => setParams({ interaction: id }, { replace: true })

  const daily = s?.daily
  const dates = useMemo(() => (daily ?? []).map((d) => d.date), [daily])
  const series = useCallback(
    (tk: ChartTokens) => [
      {
        name: t('aiReview.notFlagged'),
        values: (daily ?? []).map((d) => d.total - d.flagged),
        color: tk.ok,
      },
      {
        name: t('aiReview.flagged'),
        values: (daily ?? []).map((d) => d.flagged),
        color: tk.problem,
      },
    ],
    [daily, t],
  )
  const byFlag = useMemo(
    () => (s?.by_flag ?? []).map((x) => ({ ...x, label: t(`aiReview.flags.${x.name}`) })),
    [s, t],
  )

  return (
    <>
      <PageHeader title={t('aiReview.title')} description={t('aiReview.description')} />
      <ErrorMessage error={stats.error ?? error} className="mb-4" />
      <div className="mb-4 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatTile
          icon={<Sparkles />}
          label={t('aiReview.kpi.total')}
          value={s?.total}
          footer={t('charts.signupsCaption', { days: s?.days ?? 30 })}
        />
        <StatTile icon={<Flag />} label={t('aiReview.kpi.flagged')} value={s?.flagged} />
        <StatTile
          icon={<MessageSquareWarning />}
          label={t('aiReview.kpi.open')}
          value={s?.open_reviews}
        />
        <StatTile
          icon={<HeartPulse />}
          label={t('aiReview.kpi.critical')}
          value={s?.critical_open}
          footer={t('aiReview.kpi.criticalHint')}
        />
      </div>
      <div className="mb-6 grid gap-4 xl:grid-cols-3">
        <StackedDailyChart
          className="xl:col-span-2"
          title={t('aiReview.perDay')}
          caption={t('charts.signupsCaption', { days: s?.days ?? 30 })}
          dates={dates}
          series={series}
          loading={stats.isLoading}
          onDayClick={(d) => {
            setShow('all')
            setDay(d)
          }}
        />
        <RankedChart
          title={t('aiReview.byFlag')}
          caption={t('aiReview.byFlagHint')}
          items={byFlag}
          loading={stats.isLoading}
          onItemClick={(item) => {
            setShow('all')
            setFlag(item.name)
          }}
        />
      </div>

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <FilterInput value={search} onChange={setSearch} placeholder={t('aiReview.search')} />
        <NativeSelect
          aria-label={t('aiReview.show')}
          className="h-9 w-40"
          value={show}
          onChange={(e) => setShow(e.target.value as 'flagged' | 'all')}
        >
          <option value="flagged">{t('aiReview.flaggedOnly')}</option>
          <option value="all">{t('aiReview.allQuestions')}</option>
        </NativeSelect>
        <NativeSelect
          aria-label={t('aiReview.severityFilter')}
          className="h-9 w-36"
          value={severity}
          onChange={(e) => setSeverity(e.target.value)}
        >
          <option value="">{t('aiReview.anySeverity')}</option>
          {SEVERITIES.map((x) => (
            <option key={x} value={x}>
              {t(`aiReview.severity.${x}`)}
            </option>
          ))}
        </NativeSelect>
        <NativeSelect
          aria-label={t('aiReview.flagFilter')}
          className="h-9 w-48"
          value={flag}
          onChange={(e) => setFlag(e.target.value)}
        >
          <option value="">{t('aiReview.anyFlag')}</option>
          {AI_FLAGS.map((x) => (
            <option key={x} value={x}>
              {t(`aiReview.flags.${x}`)}
            </option>
          ))}
        </NativeSelect>
        <NativeSelect
          aria-label={t('aiReview.reviewFilter')}
          className="h-9 w-40"
          value={reviewStatus}
          onChange={(e) => setReviewStatus(e.target.value)}
        >
          <option value="">{t('aiReview.anyReview')}</option>
          {REVIEW.map((x) => (
            <option key={x} value={x}>
              {t(`aiReview.review.${x}`)}
            </option>
          ))}
        </NativeSelect>
        <NativeSelect
          aria-label={t('documents.filterResult')}
          className="h-9 w-40"
          value={result}
          onChange={(e) => {
            setResult(e.target.value)
            if (e.target.value) setShow('all')
          }}
        >
          {(['', 'answered', 'saved', 'failed'] as const).map((r) => (
            <option key={r} value={r}>
              {t(`documents.results.${r || 'all'}`)}
            </option>
          ))}
        </NativeSelect>
        {day && (
          <Button size="sm" variant="secondary" onClick={() => setDay(null)}>
            {formatDate(day, { timeZone: 'UTC' })} <X />
          </Button>
        )}
        <span className="text-muted-foreground text-sm">
          {t('aiReview.count', { count: data?.total ?? 0 })}
        </span>
      </div>

      {isLoading ? (
        <Skeleton className="h-96" />
      ) : !data?.items.length && !selected ? (
        <EmptyState
          icon={<ShieldAlert />}
          title={t('aiReview.empty')}
          description={t('aiReview.emptyHint')}
        />
      ) : (
        <Card className="grid min-h-[560px] overflow-hidden lg:grid-cols-[minmax(300px,420px)_1fr]">
          <div className="max-h-[75vh] overflow-y-auto border-b lg:border-e lg:border-b-0">
            {data?.items.map((row) => (
              <InteractionRow
                key={row.id}
                row={row}
                active={row.id === activeId}
                onSelect={() => select(row.id)}
              />
            ))}
          </div>
          <div className="min-w-0">{activeId && <Detail key={activeId} id={activeId} />}</div>
        </Card>
      )}
    </>
  )
}
