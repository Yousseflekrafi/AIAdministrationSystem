import { Bot, Download, FileText, MessageSquareText, RotateCcw, Search } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { ErrorMessage } from '@/components/ui/error-message'
import { Input, NativeSelect } from '@/components/ui/input'
import { Badge, EmptyState, PageHeader, Skeleton } from '@/components/ui/misc'
import { useActiveOrganization } from '@/features/organizations/api'
import { apiGetFile, saveBlob } from '@/lib/api'
import { formatDateTime, formatRelative } from '@/lib/format'
import { useDebounced } from '@/lib/use-debounced'
import { cn } from '@/lib/utils'
import { TabBar } from '@/components/ui/tab-bar'
import { useAuthStore } from '@/stores/auth-store'

import { type ConversationItem, useMyConversation, useMyConversations } from './api'
import { DocumentsBrowser } from './documents-browser'

type DocTab = 'ai' | 'files'

function Conversation({ organizationId, id }: { organizationId: string; id: string }) {
  const { t } = useTranslation()
  const { data, isLoading, error } = useMyConversation(organizationId, id)
  const first = data?.[0]
  const download = async () => {
    try {
      const { blob, filename } = await apiGetFile(
        `/organizations/${organizationId}/ai/conversations/${id}/export`,
      )
      saveBlob(blob, filename)
    } catch {
      toast.error(t('documents.downloadFailed'))
    }
  }
  if (isLoading) return <Skeleton className="m-5 h-64" />
  if (error || !data) return <ErrorMessage error={error} className="m-5" />
  return (
    <div className="flex h-full flex-col">
      <div className="flex flex-wrap items-center gap-2 border-b p-4">
        <p className="min-w-0 flex-1 font-medium">{first?.resource_label}</p>
        <Button size="sm" variant="outline" onClick={() => void download()}>
          <Download /> {t('documents.downloadMd')}
        </Button>
      </div>
      <ol className="flex-1 space-y-4 overflow-y-auto p-5">
        {data.map((item) => (
          <li key={item.id} className="space-y-2">
            <p className="text-muted-foreground text-xs">{formatDateTime(item.created_at)}</p>
            <div className="bg-muted/60 rounded-xl rounded-ss-sm p-3 text-sm whitespace-pre-wrap">
              {item.question}
            </div>
            <div className="bg-primary/10 ms-8 flex gap-2 rounded-xl rounded-se-sm p-3 text-sm">
              <Bot className="text-muted-foreground mt-0.5 size-4 shrink-0" aria-hidden />
              <div className="min-w-0 flex-1 space-y-1.5">
                <p>
                  {t(`aiReview.result.${item.result_kind}`, { defaultValue: item.result_kind })}
                  {item.result_summary && (
                    <span className="text-muted-foreground"> — {item.result_summary}</span>
                  )}
                </p>
                <AnswerMeta item={item} />
              </div>
            </div>
          </li>
        ))}
      </ol>
    </div>
  )
}

/** How the answer was produced: a saved answer (free) or the model, with its stored response. */
function AnswerMeta({ item }: { item: ConversationItem }) {
  const { t } = useTranslation()
  const tokens = (item.input_tokens ?? 0) + (item.output_tokens ?? 0)
  return (
    <div className="space-y-1">
      <p className="text-muted-foreground flex flex-wrap items-center gap-1.5 text-xs">
        {item.from_cache ? (
          <Badge tone="success">{t('ai.saved.badge')}</Badge>
        ) : (
          item.model && <Badge>{item.model}</Badge>
        )}
        {!item.from_cache && item.latency_ms ? (
          <span>{t('documents.answeredIn', { ms: Math.round(item.latency_ms) })}</span>
        ) : null}
        {tokens > 0 && <span>{t('documents.tokens', { count: tokens })}</span>}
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
  )
}

const RESULTS = ['', 'answered', 'saved', 'failed'] as const

function MyConversations({ organizationId }: { organizationId: string }) {
  const { t } = useTranslation()
  const [search, setSearch] = useState('')
  const [resourceId, setResourceId] = useState('')
  const [result, setResult] = useState<(typeof RESULTS)[number]>('')
  const debounced = useDebounced(search, 300)
  const filtering = Boolean(debounced.trim() || resourceId || result)
  const all = useMyConversations(organizationId)
  const { data, isLoading, error } = useMyConversations(organizationId, {
    search: debounced,
    resource_id: resourceId,
    result,
  })
  const tables = useMemo(() => {
    const seen = new Map<string, string>()
    for (const c of all.data ?? []) if (c.resource_id) seen.set(c.resource_id, c.resource_label)
    return [...seen.entries()].sort((a, b) => a[1].localeCompare(b[1]))
  }, [all.data])
  const [selected, setSelected] = useState<string | null>(null)
  const visible = data ?? []
  const active =
    (selected && visible.some((c) => c.conversation_id === selected) ? selected : null) ??
    visible[0]?.conversation_id ??
    null
  if (isLoading) return <Skeleton className="h-96" />
  if (error) return <ErrorMessage error={error} />
  const filters = (
    <div className="mb-3 flex flex-wrap items-center gap-2">
      <div className="relative min-w-0 flex-1 sm:max-w-xs">
        <Search className="text-muted-foreground absolute start-2.5 top-2.5 size-4" aria-hidden />
        <Input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder={t('documents.searchQuestions')}
          aria-label={t('documents.searchQuestions')}
          className="ps-8"
        />
      </div>
      <NativeSelect
        aria-label={t('documents.filterTable')}
        value={resourceId}
        onChange={(e) => setResourceId(e.target.value)}
        className="w-auto"
      >
        <option value="">{t('documents.allTables')}</option>
        {tables.map(([id, label]) => (
          <option key={id} value={id}>
            {label}
          </option>
        ))}
      </NativeSelect>
      <NativeSelect
        aria-label={t('documents.filterResult')}
        value={result}
        onChange={(e) => setResult(e.target.value as typeof result)}
        className="w-auto"
      >
        {RESULTS.map((r) => (
          <option key={r} value={r}>
            {t(`documents.results.${r || 'all'}`)}
          </option>
        ))}
      </NativeSelect>
    </div>
  )
  if (!visible.length && filtering)
    return (
      <>
        {filters}
        <p className="text-muted-foreground rounded-lg border p-6 text-center text-sm">
          {t('documents.noMatch')}
        </p>
      </>
    )
  if (!visible.length)
    return (
      <EmptyState
        icon={<MessageSquareText />}
        title={t('documents.noConversations')}
        description={t('documents.noConversationsHint')}
        action={
          <Button asChild>
            <Link to="/app/ai">{t('nav.ask')}</Link>
          </Button>
        }
      />
    )
  return (
    <>
      <p className="text-muted-foreground mb-3 text-sm">{t('documents.conversationsPrivacy')}</p>
      {filters}
      <Card className="grid min-h-[480px] overflow-hidden lg:grid-cols-[minmax(280px,380px)_1fr]">
        <div className="max-h-[70vh] overflow-y-auto border-b lg:border-e lg:border-b-0">
          {visible.map((c) => (
            <button
              key={c.conversation_id}
              type="button"
              onClick={() => setSelected(c.conversation_id)}
              aria-current={c.conversation_id === active || undefined}
              className={cn(
                'flex w-full flex-col gap-1 border-b px-4 py-3 text-start last:border-b-0',
                c.conversation_id === active ? 'bg-accent' : 'hover:bg-accent/50',
              )}
            >
              <span className="flex items-center gap-2">
                <span className="min-w-0 flex-1 truncate text-sm font-medium">{c.title}</span>
                <span className="text-muted-foreground shrink-0 text-xs">
                  {formatRelative(c.last_at)}
                </span>
              </span>
              <span className="flex flex-wrap items-center gap-1.5">
                <Badge className="font-normal">{c.resource_label}</Badge>
                <span className="text-muted-foreground text-xs">
                  {t('documents.questions', { count: c.questions })}
                </span>
                {c.resource_id && (
                  <Link
                    to={`/app/data/${c.resource_id}?ask=1`}
                    onClick={(e) => e.stopPropagation()}
                    className="text-primary ms-auto flex items-center gap-1 text-xs hover:underline"
                  >
                    <RotateCcw className="size-3" aria-hidden /> {t('ai.askAgain')}
                  </Link>
                )}
              </span>
            </button>
          ))}
        </div>
        <div className="min-w-0">
          {active && <Conversation key={active} organizationId={organizationId} id={active} />}
        </div>
      </Card>
    </>
  )
}

/** GED for companies: my AI conversations (private) and the company's shared files. */
export function DocumentsPage() {
  const { t } = useTranslation()
  const { organization } = useActiveOrganization()
  const me = useAuthStore((s) => s.user?.id)
  const [params, setParams] = useSearchParams()
  const tab: DocTab = params.get('tab') === 'files' ? 'files' : 'ai'
  if (!organization) return null
  const role = organization.role
  return (
    <>
      <PageHeader title={t('documents.title')} description={t('documents.description')} />
      <TabBar<DocTab>
        label={t('documents.title')}
        value={tab}
        onChange={(next) => setParams({ tab: next }, { replace: true })}
        tabs={[
          { id: 'ai', label: t('documents.tabs.ai'), icon: Bot },
          { id: 'files', label: t('documents.tabs.files'), icon: FileText },
        ]}
      />
      {tab === 'ai' ? (
        <MyConversations organizationId={organization.id} />
      ) : (
        <DocumentsBrowser
          base={`/organizations/${organization.id}/documents`}
          canUpload={role !== 'viewer'}
          canChange={(d) => role === 'owner' || role === 'admin' || d.uploaded_by === me}
        />
      )}
    </>
  )
}
