import {
  ArrowLeft,
  Headset,
  Lock,
  MessageSquarePlus,
  Search,
  Send,
  ShieldCheck,
  Users,
} from 'lucide-react'
import { type KeyboardEvent, useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router'

import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { ErrorMessage } from '@/components/ui/error-message'
import { Input, Textarea } from '@/components/ui/input'
import { Avatar, Badge, EmptyState, PageHeader, Skeleton } from '@/components/ui/misc'
import { formatDateTime } from '@/lib/format'
import { cn, initials } from '@/lib/utils'
import { useAuthStore } from '@/stores/auth-store'

import {
  type Conversation,
  type ConversationKind,
  type Person,
  useContacts,
  useConversations,
  useMarkRead,
  useSendMessage,
  useStartConversation,
  useThread,
} from './api'

/**
 * Each conversation kind has its own surface so you always know who you are
 * talking to: platform team (primary tint), support with a company owner (amber
 * tint), colleagues (neutral).
 */
const KIND_STYLE: Record<ConversationKind, { surface: string; chip: string; icon: typeof Users }> =
  {
    staff: { surface: 'bg-primary/[0.06]', chip: 'bg-primary/15 text-primary', icon: ShieldCheck },
    support: { surface: 'bg-warning/[0.10]', chip: 'bg-warning/25 text-foreground', icon: Headset },
    company: {
      surface: 'bg-muted/40',
      chip: 'bg-secondary text-secondary-foreground',
      icon: Users,
    },
  }

function personRole(p: Person, t: (k: string) => string): string {
  if (p.platform_role) return t(`admin.roles.${p.platform_role}`)
  if (p.org_role) return t(`roles.${p.org_role}`)
  return ''
}

function ConversationTitle({ c }: { c: Conversation }) {
  const { t } = useTranslation()
  return (
    <>
      <span className="truncate font-medium">
        {c.other?.full_name ?? t('messages.deletedUser')}
      </span>
      <span className="text-muted-foreground truncate text-xs">
        {c.kind === 'support' && c.organization
          ? t('messages.supportWith', { org: c.organization.name })
          : c.other
            ? personRole(c.other, t)
            : ''}
        {c.kind === 'company' && c.organization ? ` · ${c.organization.name}` : ''}
      </span>
    </>
  )
}

function NewMessageDialog({
  open,
  onOpenChange,
  onStarted,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  onStarted: (id: string) => void
}) {
  const { t } = useTranslation()
  const { data: groups, isLoading } = useContacts(open)
  const start = useStartConversation()
  const [query, setQuery] = useState('')
  const q = query.toLowerCase()
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[85vh] overflow-hidden">
        <DialogHeader>
          <DialogTitle>{t('messages.new')}</DialogTitle>
        </DialogHeader>
        <div className="relative">
          <Search className="text-muted-foreground absolute start-2.5 top-2.5 size-4" aria-hidden />
          <Input
            className="ps-8"
            autoFocus
            placeholder={t('messages.search')}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <ErrorMessage error={start.error} />
        <div className="-mx-2 max-h-[55vh] overflow-y-auto px-2">
          {isLoading ? (
            <Skeleton className="h-32" />
          ) : !groups?.length ? (
            <p className="text-muted-foreground py-6 text-center text-sm">
              {t('messages.noContacts')}
            </p>
          ) : (
            groups.map((g) => {
              const people = g.people.filter((p) =>
                `${p.full_name} ${p.email}`.toLowerCase().includes(q),
              )
              if (people.length === 0) return null
              const style = KIND_STYLE[g.kind]
              return (
                <section key={`${g.kind}-${g.organization?.id ?? 'staff'}`} className="mb-3">
                  <p className="mb-1 flex items-center gap-2 text-xs font-medium">
                    <span
                      className={cn(
                        'inline-flex items-center gap-1 rounded px-1.5 py-0.5',
                        style.chip,
                      )}
                    >
                      <style.icon className="size-3" /> {t(`messages.kinds.${g.kind}`)}
                    </span>
                    {g.organization && (
                      <span className="text-muted-foreground">{g.organization.name}</span>
                    )}
                  </p>
                  <ul className={cn('divide-y rounded-lg border', style.surface)}>
                    {people.map((p) => (
                      <li key={p.id}>
                        <button
                          type="button"
                          disabled={start.isPending}
                          onClick={() =>
                            start.mutate(
                              { user_id: p.id, organization_id: g.organization?.id ?? null },
                              {
                                onSuccess: (c) => {
                                  onOpenChange(false)
                                  onStarted(c.id)
                                },
                              },
                            )
                          }
                          className="hover:bg-accent/60 flex w-full items-center gap-3 px-3 py-2 text-start text-sm"
                        >
                          <Avatar label={initials(p.full_name)} className="size-7" />
                          <span className="min-w-0 flex-1">
                            <span className="block truncate font-medium">{p.full_name}</span>
                            <span className="text-muted-foreground block truncate text-xs">
                              {p.email}
                            </span>
                          </span>
                          <span className="text-muted-foreground text-xs">{personRole(p, t)}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                </section>
              )
            })
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}

function Thread({ conversation, onBack }: { conversation: Conversation; onBack: () => void }) {
  const { t } = useTranslation()
  const me = useAuthStore((s) => s.user)
  const { data: messages, isLoading, error } = useThread(conversation.id)
  const send = useSendMessage(conversation.id)
  const markRead = useMarkRead()
  const [draft, setDraft] = useState('')
  const endRef = useRef<HTMLDivElement>(null)
  const style = KIND_STYLE[conversation.kind]
  const count = messages?.length ?? 0
  const { mutate: read } = markRead

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: 'end' })
    if (conversation.unread > 0) read(conversation.id)
  }, [count, conversation.id, conversation.unread, read])

  const submit = () => {
    const body = draft.trim()
    if (!body) return
    send.mutate(body, { onSuccess: () => setDraft('') })
  }
  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      submit()
    }
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex items-center gap-3 border-b px-4 py-3">
        <Button
          variant="ghost"
          size="icon"
          className="md:hidden"
          onClick={onBack}
          aria-label={t('common.close')}
        >
          <ArrowLeft className="rtl:rotate-180" />
        </Button>
        <Avatar label={initials(conversation.other?.full_name ?? '?')} />
        <div className="flex min-w-0 flex-1 flex-col">
          <ConversationTitle c={conversation} />
        </div>
        <span
          className={cn(
            'inline-flex items-center gap-1 rounded px-2 py-0.5 text-xs font-medium',
            style.chip,
          )}
        >
          <style.icon className="size-3.5" /> {t(`messages.kinds.${conversation.kind}`)}
        </span>
      </div>
      <div
        className={cn('min-h-0 flex-1 space-y-2 overflow-y-auto px-4 py-4', style.surface)}
        aria-live="polite"
      >
        <ErrorMessage error={error} />
        {isLoading && <Skeleton className="h-20" />}
        {messages?.map((m) => {
          const mine = m.sender_id === me?.id
          return (
            <div key={m.id} className={cn('flex', mine ? 'justify-end' : 'justify-start')}>
              <div
                className={cn(
                  'max-w-[75%] rounded-2xl px-3.5 py-2 text-sm shadow-xs',
                  mine
                    ? 'bg-primary text-primary-foreground rounded-ee-sm'
                    : 'bg-card rounded-es-sm border',
                )}
              >
                {/* Plain text only: message bodies are never rendered as HTML. */}
                <p className="break-words whitespace-pre-wrap">{m.body}</p>
                <p
                  className={cn(
                    'mt-1 text-[10px]',
                    mine ? 'text-primary-foreground/70' : 'text-muted-foreground',
                  )}
                >
                  {formatDateTime(m.created_at)}
                </p>
              </div>
            </div>
          )
        })}
        <div ref={endRef} />
      </div>
      {conversation.can_send ? (
        <div className="border-t p-3">
          <ErrorMessage error={send.error} className="mb-2" />
          <div className="flex items-end gap-2">
            <Textarea
              rows={2}
              maxLength={4000}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={onKeyDown}
              placeholder={t('messages.placeholder')}
              aria-label={t('messages.placeholder')}
              className="min-h-0 resize-none"
            />
            <Button
              onClick={submit}
              loading={send.isPending}
              disabled={!draft.trim()}
              aria-label={t('messages.send')}
            >
              {!send.isPending && <Send className="rtl:-scale-x-100" />}
            </Button>
          </div>
          <p className="text-muted-foreground mt-1 text-[11px]">{t('messages.hint')}</p>
        </div>
      ) : (
        <p className="text-muted-foreground flex items-center gap-2 border-t px-4 py-3 text-sm">
          <Lock className="size-4" /> {t('messages.closed')}
        </p>
      )}
    </div>
  )
}

export function MessengerPage() {
  const { t } = useTranslation()
  const { data: conversations, isLoading, error } = useConversations()
  // Deep link (e.g. "Message owner" in the back office) opens that thread directly.
  const [params] = useSearchParams()
  const [activeId, setActiveId] = useState<string | null>(params.get('conversation'))
  const [composing, setComposing] = useState(false)
  const active = useMemo(
    () => conversations?.find((c) => c.id === activeId) ?? null,
    [conversations, activeId],
  )

  return (
    <>
      <PageHeader
        title={t('messages.title')}
        actions={
          <Button
            onClick={() => {
              // Close the open thread first: no stale composer may receive text meant for the new recipient.
              setActiveId(null)
              setComposing(true)
            }}
          >
            <MessageSquarePlus /> {t('messages.new')}
          </Button>
        }
      />
      <ErrorMessage error={error} className="mb-3" />
      <Card className="grid h-[calc(100svh-14rem)] min-h-[28rem] overflow-hidden md:grid-cols-[20rem_1fr]">
        <aside className={cn('min-h-0 overflow-y-auto border-e', active && 'hidden md:block')}>
          {isLoading ? (
            <div className="space-y-2 p-3">
              <Skeleton className="h-14" />
              <Skeleton className="h-14" />
            </div>
          ) : !conversations?.length ? (
            <div className="p-4">
              <EmptyState title={t('messages.empty')} description={t('messages.emptyHint')} />
            </div>
          ) : (
            <ul>
              {conversations.map((c) => {
                const style = KIND_STYLE[c.kind]
                return (
                  <li key={c.id}>
                    <button
                      type="button"
                      onClick={() => setActiveId(c.id)}
                      className={cn(
                        'flex w-full items-start gap-3 border-b px-3 py-3 text-start transition-colors',
                        style.surface,
                        c.id === activeId
                          ? 'ring-primary/40 ring-2 ring-inset'
                          : 'hover:brightness-95',
                      )}
                    >
                      <span className="relative">
                        <Avatar label={initials(c.other?.full_name ?? '?')} />
                        <style.icon
                          className="bg-card absolute -end-1 -bottom-1 size-4 rounded-full border p-0.5"
                          aria-label={t(`messages.kinds.${c.kind}`)}
                        />
                      </span>
                      <span className="flex min-w-0 flex-1 flex-col text-sm">
                        <ConversationTitle c={c} />
                        {c.last_message && (
                          <span
                            className={cn(
                              'truncate text-xs',
                              c.unread ? 'text-foreground font-medium' : 'text-muted-foreground',
                            )}
                          >
                            {c.last_message.body}
                          </span>
                        )}
                      </span>
                      {c.unread > 0 && (
                        <Badge
                          tone="primary"
                          aria-label={t('messages.unread', { count: c.unread })}
                        >
                          {c.unread}
                        </Badge>
                      )}
                    </button>
                  </li>
                )
              })}
            </ul>
          )}
        </aside>
        <section className={cn('min-h-0', !active && 'hidden md:block')}>
          {active ? (
            <Thread key={active.id} conversation={active} onBack={() => setActiveId(null)} />
          ) : (
            <div className="text-muted-foreground flex h-full items-center justify-center text-sm">
              {t('messages.pick')}
            </div>
          )}
        </section>
      </Card>
      <NewMessageDialog open={composing} onOpenChange={setComposing} onStarted={setActiveId} />
    </>
  )
}
