import { Loader2, ShieldAlert, ShieldCheck } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Logo } from '@/components/layout/logo'
import { AccessLabel } from '@/components/ui/access-label'
import { EmptyState } from '@/components/ui/misc'
import { DataTable } from '@/features/data/data-table-page'
import { ApiError } from '@/lib/api'
import type { OrgRole, ResourceView } from '@/lib/types'
import { cn } from '@/lib/utils'
import { useEmbedStore } from '@/stores/embed-store'
import { type Theme, useUiStore } from '@/stores/ui-store'

interface InitMessage {
  type: 'aap:init'
  token: string
  resource?: string
  lang?: string
  theme?: Theme
}

interface SessionResponse {
  access_token: string
  expires_at: string
  role: OrgRole
  external_user_name: string
  organization_name: string
  resources: ResourceView[]
}

type State = 'waiting' | 'starting' | 'ready' | 'standalone' | 'expired' | 'error'

function isInit(data: unknown): data is InitMessage {
  return (
    typeof data === 'object' &&
    data !== null &&
    (data as { type?: unknown }).type === 'aap:init' &&
    typeof (data as { token?: unknown }).token === 'string'
  )
}

/**
 * AAP inside a customer's page. Handshake: we announce "aap:ready" to the parent, the
 * parent answers with a one-time token, and the server checks that token together with
 * the parent origin the *browser* reported (event.origin) before opening a session.
 */
export function EmbedPage() {
  const { t, i18n } = useTranslation()
  const session = useEmbedStore()
  const setTheme = useUiStore((s) => s.setTheme)
  const [state, setState] = useState<State>(() =>
    window.parent === window ? 'standalone' : 'waiting',
  )
  const [error, setError] = useState<string | null>(null)
  const [activeId, setActiveId] = useState<string | null>(null)
  const parentOrigin = useRef<string | null>(null)
  // The handshake runs once; translations/theme are read through refs so a language
  // change requested by the parent cannot restart it (and mint another token).
  const tRef = useRef(t)
  const prefs = useRef({ i18n, setTheme })
  useEffect(() => {
    tRef.current = t
    prefs.current = { i18n, setTheme }
  })
  const requested = useRef<string | undefined>(
    new URLSearchParams(window.location.search).get('resource') ?? undefined,
  )

  useEffect(() => {
    if (window.parent === window) return
    const onMessage = (event: MessageEvent) => {
      if (event.source !== window.parent || !isInit(event.data)) return
      const init = event.data
      if (parentOrigin.current) return // one session per page load
      parentOrigin.current = event.origin
      const { i18n: i18next, setTheme: applyTheme } = prefs.current
      if (init.lang && init.lang !== i18next.resolvedLanguage)
        void i18next.changeLanguage(init.lang)
      if (init.theme) applyTheme(init.theme)
      if (init.resource) requested.current = init.resource
      setState('starting')
      void fetch('/api/v1/embed/session', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({ token: init.token, parent_origin: event.origin }),
      })
        .then(async (response) => {
          if (!response.ok) {
            const body = (await response.json().catch(() => ({}))) as {
              error?: { message?: string }
            }
            throw new ApiError(
              response.status,
              'EMBED',
              body.error?.message ?? tRef.current('embed.failed'),
              null,
            )
          }
          const data = (await response.json()) as SessionResponse
          useEmbedStore.getState().start(data)
          const wanted = data.resources.find(
            (r) => r.id === requested.current || r.slug === requested.current,
          )
          setActiveId((wanted ?? data.resources[0])?.id ?? null)
          setState('ready')
        })
        .catch((e: unknown) => {
          setError(e instanceof Error ? e.message : tRef.current('embed.failed'))
          setState('error')
        })
    }
    const onExpired = () => {
      useEmbedStore.getState().clear()
      setState('expired')
      if (parentOrigin.current)
        window.parent.postMessage({ type: 'aap:expired' }, parentOrigin.current)
    }
    window.addEventListener('message', onMessage)
    window.addEventListener('aap:embed-expired', onExpired)
    // Nothing secret here: just "I'm loaded, send me a token".
    window.parent.postMessage({ type: 'aap:ready' }, '*')
    return () => {
      window.removeEventListener('message', onMessage)
      window.removeEventListener('aap:embed-expired', onExpired)
    }
  }, [])

  // Let the parent size the iframe to the content.
  useEffect(() => {
    if (state !== 'ready' || !parentOrigin.current) return
    const origin = parentOrigin.current
    const observer = new ResizeObserver(() =>
      window.parent.postMessage(
        { type: 'aap:resize', height: document.documentElement.scrollHeight },
        origin,
      ),
    )
    observer.observe(document.body)
    return () => observer.disconnect()
  }, [state])

  if (state === 'standalone') {
    return (
      <div className="flex min-h-svh items-center justify-center p-6">
        <EmptyState
          icon={<ShieldCheck />}
          title={t('embed.standaloneTitle')}
          description={t('embed.standalone')}
        />
      </div>
    )
  }
  if (state === 'error' || state === 'expired') {
    return (
      <div className="flex min-h-[320px] items-center justify-center p-6">
        <EmptyState
          icon={<ShieldAlert />}
          title={state === 'expired' ? t('embed.expiredTitle') : t('embed.failedTitle')}
          description={state === 'expired' ? t('embed.expired') : (error ?? undefined)}
        />
      </div>
    )
  }
  if (state !== 'ready') {
    return (
      <div className="text-muted-foreground flex min-h-[320px] items-center justify-center gap-2 text-sm">
        <Loader2 className="size-4 animate-spin" aria-hidden /> {t('embed.connecting')}
      </div>
    )
  }

  const active = session.resources.find((r) => r.id === activeId) ?? session.resources[0]
  return (
    <div className="bg-background p-4">
      <header className="mb-4 flex flex-wrap items-center gap-3">
        {session.resources.length > 1 ? (
          <nav
            className="bg-muted inline-flex flex-wrap rounded-md p-0.5"
            aria-label={t('embed.resources')}
          >
            {session.resources.map((r) => (
              <button
                key={r.id}
                type="button"
                onClick={() => setActiveId(r.id)}
                aria-current={r.id === active?.id || undefined}
                className={cn(
                  'rounded-[5px] px-3 py-1.5 text-sm transition-colors',
                  r.id === active?.id
                    ? 'bg-background font-medium shadow-xs'
                    : 'text-muted-foreground hover:text-foreground',
                )}
              >
                {r.label}
              </button>
            ))}
          </nav>
        ) : (
          <h1 className="text-lg font-semibold">{active?.label}</h1>
        )}
        {active && <AccessLabel operations={active.operations} />}
        <span className="text-muted-foreground ms-auto flex items-center gap-2 text-xs">
          {t('embed.signedInAs', { name: session.externalUserName ?? '' })}
          <span aria-hidden>·</span>
          <span className="inline-flex items-center gap-1">
            {t('embed.poweredBy')} <Logo className="text-xs [&_svg]:size-4" />
          </span>
        </span>
      </header>
      {active ? (
        <DataTable key={active.id} resource={active} />
      ) : (
        <EmptyState icon={<ShieldAlert />} title={t('data.noResources')} />
      )}
    </div>
  )
}
