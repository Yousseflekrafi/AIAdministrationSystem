import { Archive, BellRing, Bot, FileText, Inbox } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'

import { Card } from '@/components/ui/card'
import { ErrorMessage } from '@/components/ui/error-message'
import { NativeSelect } from '@/components/ui/input'
import { Badge, EmptyState, PageHeader, Skeleton } from '@/components/ui/misc'
import { TabBar } from '@/components/ui/tab-bar'
import { FilterInput } from '@/components/ui/toolbar'
import { DocumentsBrowser } from '@/features/documents/documents-browser'
import { formatDateTime, formatRelative } from '@/lib/format'
import { cn } from '@/lib/utils'

import {
  type AIReviewStatus,
  useAdminOrganizations,
  useAIInteractions,
  useAllAlerts,
  useInboxMessages,
} from './api'
import { InboxConversation } from './inbox-page'

const TABS = ['inbox', 'alerts', 'ai', 'files'] as const
type ArchiveTab = (typeof TABS)[number]

function ArchivedInbox() {
  const { t } = useTranslation()
  const [search, setSearch] = useState('')
  const [selected, setSelected] = useState<string | null>(null)
  const { data, isLoading, error } = useInboxMessages({
    archived: true,
    search: search.trim() || undefined,
  })
  const active = selected ?? data?.items[0]?.id ?? null
  return (
    <>
      <div className="mb-3 flex items-center gap-2">
        <FilterInput value={search} onChange={setSearch} placeholder={t('inbox.search')} />
        <span className="text-muted-foreground text-sm">
          {t('inbox.count', { count: data?.total ?? 0 })}
        </span>
      </div>
      <ErrorMessage error={error} />
      {isLoading ? (
        <Skeleton className="h-96" />
      ) : !data?.items.length ? (
        <EmptyState
          icon={<Archive />}
          title={t('archive.emptyInbox')}
          description={t('archive.emptyInboxHint')}
        />
      ) : (
        <Card className="grid min-h-[520px] overflow-hidden lg:grid-cols-[minmax(280px,380px)_1fr]">
          <div className="max-h-[70vh] overflow-y-auto border-b lg:border-e lg:border-b-0">
            {data.items.map((m) => (
              <button
                key={m.id}
                type="button"
                onClick={() => setSelected(m.id)}
                aria-current={m.id === active || undefined}
                className={cn(
                  'flex w-full flex-col gap-1 border-b px-4 py-3 text-start last:border-b-0',
                  m.id === active ? 'bg-accent' : 'hover:bg-accent/50',
                )}
              >
                <span className="flex items-center gap-2">
                  <span className="min-w-0 flex-1 truncate text-sm font-medium">{m.name}</span>
                  <span className="text-muted-foreground text-xs">
                    {formatRelative(m.created_at)}
                  </span>
                </span>
                <span className="text-muted-foreground truncate text-xs">{m.email}</span>
                <span className="text-muted-foreground line-clamp-2 text-sm">{m.message}</span>
              </button>
            ))}
          </div>
          <div className="min-w-0">{active && <InboxConversation key={active} id={active} />}</div>
        </Card>
      )}
    </>
  )
}

function ResolvedAlerts() {
  const { t } = useTranslation()
  const { data, isLoading, error } = useAllAlerts(false)
  if (isLoading) return <Skeleton className="h-48" />
  return (
    <>
      <ErrorMessage error={error} />
      {!data?.length ? (
        <EmptyState icon={<BellRing />} title={t('archive.emptyAlerts')} />
      ) : (
        <ul className="divide-y rounded-lg border">
          {data.map((a) => (
            <li key={a.id} className="space-y-1 p-3 text-sm">
              <p className="flex flex-wrap items-center gap-2 font-medium">
                <Badge
                  tone={
                    a.severity === 'critical'
                      ? 'destructive'
                      : a.severity === 'warning'
                        ? 'warning'
                        : 'neutral'
                  }
                >
                  {t(`admin.alerts.severities.${a.severity}`)}
                </Badge>
                {a.title}
                <Link
                  to={`/admin/organizations/${a.organization_id}`}
                  className="text-muted-foreground font-normal hover:underline"
                >
                  {a.organization_name}
                </Link>
              </p>
              <p className="text-muted-foreground whitespace-pre-wrap">{a.message}</p>
              <p className="text-muted-foreground text-xs">
                {t('archive.alertMeta', {
                  created: formatDateTime(a.created_at),
                  resolved: a.resolved_at ? formatDateTime(a.resolved_at) : '—',
                  by: a.automatic ? t('admin.alerts.automatic') : (a.created_by_name ?? '—'),
                })}
              </p>
            </li>
          ))}
        </ul>
      )}
    </>
  )
}

function ClosedReviews() {
  const { t } = useTranslation()
  const [status, setStatus] = useState<AIReviewStatus>('reviewed')
  const { data, isLoading, error } = useAIInteractions({ review_status: status })
  return (
    <>
      <div className="mb-3 flex items-center gap-2">
        <NativeSelect
          aria-label={t('aiReview.reviewFilter')}
          className="h-9 w-44"
          value={status}
          onChange={(e) => setStatus(e.target.value as AIReviewStatus)}
        >
          {(['reviewed', 'dismissed', 'escalated'] as const).map((x) => (
            <option key={x} value={x}>
              {t(`aiReview.review.${x}`)}
            </option>
          ))}
        </NativeSelect>
        <span className="text-muted-foreground text-sm">
          {t('aiReview.count', { count: data?.total ?? 0 })}
        </span>
      </div>
      <ErrorMessage error={error} />
      {isLoading ? (
        <Skeleton className="h-48" />
      ) : !data?.items.length ? (
        <EmptyState icon={<Bot />} title={t('archive.emptyReviews')} />
      ) : (
        <ul className="divide-y rounded-lg border">
          {data.items.map((i) => (
            <li key={i.id}>
              <Link
                to={`/admin/ai?interaction=${i.id}`}
                className="hover:bg-accent/40 block space-y-1 p-3 text-sm"
              >
                <p className="flex flex-wrap items-center gap-2">
                  <span className="font-medium">{i.actor_name ?? '—'}</span>
                  <span className="text-muted-foreground">· {i.organization_name}</span>
                  {i.flags.map((f) => (
                    <Badge key={f} className="font-normal">
                      {t(`aiReview.flags.${f}`)}
                    </Badge>
                  ))}
                  <span className="text-muted-foreground ms-auto text-xs">
                    {formatDateTime(i.created_at)}
                  </span>
                </p>
                <p className="line-clamp-2">{i.question}</p>
                {i.review_note && (
                  <p className="text-muted-foreground text-xs">
                    {t('archive.note', { name: i.reviewed_by_name ?? '—', note: i.review_note })}
                  </p>
                )}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </>
  )
}

/** Super admin GED: everything archived in one place, plus the platform's own files. */
export function ArchivePage() {
  const { t } = useTranslation()
  const [params, setParams] = useSearchParams()
  const requested = params.get('tab') as ArchiveTab | null
  const tab: ArchiveTab = requested && TABS.includes(requested) ? requested : 'inbox'
  const orgs = useAdminOrganizations('')
  return (
    <>
      <PageHeader title={t('archive.title')} description={t('archive.description')} />
      <TabBar<ArchiveTab>
        label={t('archive.title')}
        value={tab}
        onChange={(next) => setParams({ tab: next }, { replace: true })}
        tabs={[
          { id: 'inbox', label: t('archive.tabs.inbox'), icon: Inbox },
          { id: 'alerts', label: t('archive.tabs.alerts'), icon: BellRing },
          { id: 'ai', label: t('archive.tabs.ai'), icon: Bot },
          { id: 'files', label: t('archive.tabs.files'), icon: FileText },
        ]}
      />
      {tab === 'inbox' && <ArchivedInbox />}
      {tab === 'alerts' && <ResolvedAlerts />}
      {tab === 'ai' && <ClosedReviews />}
      {tab === 'files' && (
        <DocumentsBrowser
          base="/admin/documents"
          canUpload
          canChange={() => true}
          organizations={(orgs.data?.items ?? []).map((o) => ({ id: o.id, name: o.name }))}
          emptyHint={t('archive.emptyFilesHint')}
        />
      )}
    </>
  )
}
