import {
  Archive,
  ArchiveRestore,
  Building2,
  Clock,
  Inbox,
  Mail,
  MailOpen,
  Reply,
  Send,
  X,
} from 'lucide-react'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { CopyButton } from '@/components/ui/copy-button'
import { ErrorMessage } from '@/components/ui/error-message'
import { NativeSelect, Textarea } from '@/components/ui/input'
import { Badge, EmptyState, PageHeader, Skeleton } from '@/components/ui/misc'
import { StatTile } from '@/components/ui/stat-tile'
import { FilterInput } from '@/components/ui/toolbar'
import { DailyLineChart, RankedChart } from '@/features/analytics/charts'
import { formatDate, formatDateTime, formatNumber, formatRelative } from '@/lib/format'
import { cn } from '@/lib/utils'

import {
  type ContactMessage,
  type ContactStatus,
  useInboxAction,
  useInboxMessage,
  useInboxMessages,
  useInboxStats,
} from './api'

const TOPICS = ['sales', 'support', 'security', 'partnership', 'other'] as const
const STATUS_TONE: Record<ContactStatus, 'warning' | 'success' | 'neutral'> = {
  new: 'warning',
  replied: 'success',
  archived: 'neutral',
}

function MessageRow({
  message,
  active,
  onSelect,
}: {
  message: ContactMessage
  active: boolean
  onSelect: () => void
}) {
  const { t } = useTranslation()
  const unread = message.read_at === null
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
        {unread && (
          <span
            className="bg-primary size-2 shrink-0 rounded-full"
            aria-label={t('inbox.unread')}
          />
        )}
        <span
          className={cn(
            'min-w-0 flex-1 truncate text-sm',
            unread ? 'font-semibold' : 'font-medium',
          )}
        >
          {message.name}
        </span>
        <span
          className="text-muted-foreground shrink-0 text-xs"
          title={formatDateTime(message.created_at)}
        >
          {formatRelative(message.created_at)}
        </span>
      </span>
      <span className="text-muted-foreground truncate text-xs">{message.email}</span>
      <span className="text-muted-foreground line-clamp-2 text-sm">{message.message}</span>
      <span className="flex gap-1.5">
        <Badge className="font-normal">{t(`site.contact.topics.${message.topic}`)}</Badge>
        <Badge tone={STATUS_TONE[message.status]} className="font-normal">
          {t(`inbox.status.${message.status}`)}
        </Badge>
      </span>
    </button>
  )
}

export function InboxConversation({ id }: { id: string }) {
  const { t } = useTranslation()
  const { data: message, isLoading, error } = useInboxMessage(id)
  const action = useInboxAction(id)
  const [reply, setReply] = useState('')
  if (isLoading) return <Skeleton className="h-96" />
  if (error || !message) return <ErrorMessage error={error} />
  const send = () =>
    action.mutate(
      { reply },
      {
        onSuccess: (m) => {
          setReply('')
          const last = m.replies[m.replies.length - 1]
          if (last?.delivered) toast.success(t('inbox.sent', { email: m.email }))
          else toast.error(t('inbox.notDelivered'))
        },
      },
    )
  return (
    <div className="flex h-full flex-col">
      <div className="space-y-3 border-b p-5">
        <div className="flex flex-wrap items-start gap-3">
          <div className="min-w-0 flex-1">
            <h2 className="text-lg font-semibold">{message.name}</h2>
            <p className="text-muted-foreground flex items-center gap-1 text-sm">
              <Mail className="size-3.5 shrink-0" aria-hidden />
              <a href={`mailto:${message.email}`} className="truncate hover:underline">
                {message.email}
              </a>
              <CopyButton value={message.email} label={t('inbox.copyEmail')} />
            </p>
            {message.company && (
              <p className="text-muted-foreground flex items-center gap-1 text-sm">
                <Building2 className="size-3.5" aria-hidden /> {message.company}
              </p>
            )}
          </div>
          <div className="flex flex-col items-end gap-2">
            <div className="flex gap-1.5">
              <Badge className="font-normal">{t(`site.contact.topics.${message.topic}`)}</Badge>
              <Badge tone={STATUS_TONE[message.status]}>
                {t(`inbox.status.${message.status}`)}
              </Badge>
            </div>
            <Button
              size="sm"
              variant="ghost"
              loading={action.isPending && !reply}
              onClick={() =>
                action.mutate({ status: message.status === 'archived' ? 'new' : 'archived' })
              }
            >
              {message.status === 'archived' ? <ArchiveRestore /> : <Archive />}
              {message.status === 'archived' ? t('inbox.reopen') : t('inbox.archive')}
            </Button>
          </div>
        </div>
      </div>
      <ol className="flex-1 space-y-4 overflow-y-auto p-5">
        <li className="space-y-1">
          <p className="text-muted-foreground flex items-center gap-1.5 text-xs">
            <Clock className="size-3" aria-hidden /> {formatDateTime(message.created_at)}
          </p>
          <div className="bg-muted/60 rounded-xl rounded-ss-sm p-4 text-sm whitespace-pre-wrap">
            {message.message}
          </div>
        </li>
        {message.replies.map((r) => (
          <li key={r.id} className="ms-8 space-y-1">
            <p className="text-muted-foreground flex items-center justify-end gap-1.5 text-xs">
              <Reply className="size-3" aria-hidden />
              {t('inbox.repliedBy', {
                name: r.author_name ?? '—',
                time: formatDateTime(r.created_at),
              })}
              {!r.delivered && <Badge tone="destructive">{t('inbox.notDeliveredShort')}</Badge>}
            </p>
            <div className="bg-primary/10 rounded-xl rounded-se-sm p-4 text-sm whitespace-pre-wrap">
              {r.body}
            </div>
          </li>
        ))}
      </ol>
      <form
        className="space-y-2 border-t p-4"
        onSubmit={(e) => {
          e.preventDefault()
          if (reply.trim().length >= 2) send()
        }}
      >
        <ErrorMessage error={action.error} />
        <Textarea
          rows={4}
          value={reply}
          maxLength={10000}
          aria-label={t('inbox.replyTo', { email: message.email })}
          placeholder={t('inbox.replyTo', { email: message.email })}
          onChange={(e) => setReply(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && (e.metaKey || e.ctrlKey) && reply.trim().length >= 2) {
              e.preventDefault()
              send()
            }
          }}
        />
        <div className="flex items-center justify-between gap-2">
          <p className="text-muted-foreground text-xs">{t('inbox.replyHint')}</p>
          <Button
            type="submit"
            loading={action.isPending && Boolean(reply)}
            disabled={reply.trim().length < 2}
          >
            {!action.isPending && <Send />} {t('inbox.sendReply')}
          </Button>
        </div>
      </form>
    </div>
  )
}

/** Messages from the public contact form: volume, topics, and replies by email. */
export function InboxPage() {
  const { t } = useTranslation()
  const stats = useInboxStats()
  const [status, setStatus] = useState('')
  const [topic, setTopic] = useState('')
  const [search, setSearch] = useState('')
  const [selected, setSelected] = useState<string | null>(null)
  const [day, setDay] = useState<string | null>(null)
  const { data, isLoading, error } = useInboxMessages({
    status: status || undefined,
    topic: topic || undefined,
    search: search.trim() || undefined,
    day: day ?? undefined,
    // Archived messages live in the Archive, not in the inbox.
    archived: false,
  })
  const s = stats.data
  const topics = useMemo(
    () => (s?.by_topic ?? []).map((x) => ({ ...x, label: t(`site.contact.topics.${x.name}`) })),
    [s, t],
  )
  const replied = s?.by_status.find((x) => x.name === 'replied')?.count
  const activeId = selected ?? data?.items[0]?.id ?? null

  return (
    <>
      <PageHeader title={t('inbox.title')} description={t('inbox.description')} />
      <ErrorMessage error={stats.error ?? error} className="mb-4" />
      <div className="mb-4 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatTile icon={<Mail />} label={t('inbox.kpi.unread')} value={s?.unread} />
        <StatTile
          icon={<Inbox />}
          label={t('inbox.kpi.open')}
          value={s?.open}
          footer={t('inbox.kpi.openHint')}
        />
        <StatTile icon={<MailOpen />} label={t('inbox.kpi.replied')} value={replied} />
        <StatTile
          icon={<Clock />}
          label={t('inbox.kpi.responseTime')}
          value={
            s === undefined
              ? undefined
              : s.avg_first_reply_hours === null
                ? '—'
                : t('inbox.kpi.hours', { count: formatNumber(s.avg_first_reply_hours) })
          }
          footer={t('inbox.kpi.responseHint')}
        />
      </div>
      <div className="mb-6 grid gap-4 xl:grid-cols-3">
        <DailyLineChart
          className="xl:col-span-2"
          chartId="inbox-received"
          title={t('inbox.received')}
          caption={t('charts.signupsCaption', { days: s?.days ?? 30 })}
          data={s?.received}
          loading={stats.isLoading}
          onDayClick={setDay}
        />
        <RankedChart
          title={t('inbox.byTopic')}
          caption={t('drill.clickBar')}
          items={topics}
          loading={stats.isLoading}
          onItemClick={(item) => setTopic(item.name)}
        />
      </div>

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <FilterInput value={search} onChange={setSearch} placeholder={t('inbox.search')} />
        <NativeSelect
          aria-label={t('inbox.statusFilter')}
          className="h-9 w-40"
          value={status}
          onChange={(e) => setStatus(e.target.value)}
        >
          <option value="">{t('inbox.allStatuses')}</option>
          {(['new', 'replied'] as const).map((x) => (
            <option key={x} value={x}>
              {t(`inbox.status.${x}`)}
            </option>
          ))}
        </NativeSelect>
        <NativeSelect
          aria-label={t('inbox.topicFilter')}
          className="h-9 w-44"
          value={topic}
          onChange={(e) => setTopic(e.target.value)}
        >
          <option value="">{t('inbox.allTopics')}</option>
          {TOPICS.map((x) => (
            <option key={x} value={x}>
              {t(`site.contact.topics.${x}`)}
            </option>
          ))}
        </NativeSelect>
        {day && (
          <Button size="sm" variant="secondary" onClick={() => setDay(null)}>
            {formatDate(day, { timeZone: 'UTC' })} <X />
          </Button>
        )}
        <span className="text-muted-foreground text-sm">
          {t('inbox.count', { count: data?.total ?? 0 })}
        </span>
        <Link
          to="/admin/archive?tab=inbox"
          className="text-muted-foreground hover:text-foreground ms-auto flex items-center gap-1 text-sm"
        >
          <Archive className="size-4" aria-hidden /> {t('archive.openArchive')}
        </Link>
      </div>

      {isLoading ? (
        <Skeleton className="h-96" />
      ) : !data?.items.length ? (
        <EmptyState icon={<Inbox />} title={t('inbox.empty')} description={t('inbox.emptyHint')} />
      ) : (
        <Card className="grid min-h-[560px] overflow-hidden lg:grid-cols-[minmax(300px,420px)_1fr]">
          <div className="max-h-[70vh] overflow-y-auto border-b lg:border-e lg:border-b-0">
            {data.items.map((m) => (
              <MessageRow
                key={m.id}
                message={m}
                active={m.id === activeId}
                onSelect={() => setSelected(m.id)}
              />
            ))}
          </div>
          <div className="min-w-0">
            {activeId && <InboxConversation key={activeId} id={activeId} />}
          </div>
        </Card>
      )}
    </>
  )
}
