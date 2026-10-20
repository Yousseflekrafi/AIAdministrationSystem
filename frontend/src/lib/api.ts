import { useAuthStore } from '@/stores/auth-store'
import { useEmbedStore } from '@/stores/embed-store'

import { idleSeconds } from './activity'
import type { TokenResponse } from './types'

const API_BASE = '/api/v1'

export interface ApiErrorDetail {
  field: string
  message: string
}

/** Mirrors the backend error envelope: {"error": {code, message, request_id}}. */
export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly requestId: string | null
  readonly details: ApiErrorDetail[]

  constructor(
    status: number,
    code: string,
    message: string,
    requestId: string | null,
    details: ApiErrorDetail[] = [],
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.requestId = requestId
    this.details = details
  }
}

interface ErrorEnvelope {
  error?: {
    code?: string
    message?: string
    request_id?: string | null
    details?: ApiErrorDetail[]
  }
}

async function toApiError(response: Response): Promise<ApiError> {
  let body: ErrorEnvelope = {}
  try {
    body = (await response.json()) as ErrorEnvelope
  } catch {
    // Non-JSON error (proxy, network appliance): fall through to a generic error.
  }
  return new ApiError(
    response.status,
    body.error?.code ?? 'HTTP_ERROR',
    body.error?.message ?? `Request failed (${response.status})`,
    body.error?.request_id ?? response.headers.get('x-request-id'),
    body.error?.details ?? [],
  )
}

let refreshInFlight: Promise<boolean> | null = null

/**
 * Exchange the HttpOnly refresh cookie for a new access token. Concurrent callers
 * share one request, because the backend rotates the refresh token on every use.
 */
export function refreshSession(): Promise<boolean> {
  refreshInFlight ??= (async () => {
    try {
      const response = await fetch(`${API_BASE}/auth/refresh`, {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        // Real use only (not this background refresh): the server ends idle sessions.
        body: JSON.stringify({ idle_seconds: idleSeconds() ?? undefined }),
      })
      if (!response.ok) {
        const idle = response.status === 401 && (await toApiError(response)).code === 'SESSION_IDLE'
        useAuthStore.getState().clear(idle ? 'idle' : null)
        return false
      }
      const data = (await response.json()) as TokenResponse
      useAuthStore.getState().setSession(data.access_token, data.user, data.idle_timeout_seconds)
      return true
    } catch {
      useAuthStore.getState().clear()
      return false
    } finally {
      refreshInFlight = null
    }
  })()
  return refreshInFlight
}

type Method = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'

interface RequestOptions {
  method?: Method
  body?: unknown
  query?: Record<string, string | number | undefined | null>
  auth?: boolean
  signal?: AbortSignal
}

/**
 * Inside an embedded panel, data calls go to the embed API with the embed session
 * (memory only). Nothing else is reachable from an embed: other paths keep the
 * normal (absent) member session and are refused by the server.
 */
function route(path: string): { url: string; token: string | null; embedded: boolean } {
  const embedToken = useEmbedStore.getState().token
  if (embedToken && path.startsWith('/resources/')) {
    return { url: `${API_BASE}/embed${path}`, token: embedToken, embedded: true }
  }
  return { url: `${API_BASE}${path}`, token: useAuthStore.getState().accessToken, embedded: false }
}

export async function api<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, query, auth = true, signal } = options
  const target = route(path)
  let url = target.url
  if (query) {
    const params = new URLSearchParams()
    for (const [key, value] of Object.entries(query)) {
      if (value !== undefined && value !== null && value !== '') params.set(key, String(value))
    }
    const qs = params.toString()
    if (qs) url += `?${qs}`
  }

  const send = (): Promise<Response> => {
    const headers: Record<string, string> = { Accept: 'application/json' }
    // File uploads: the browser sets the multipart boundary itself.
    const form = body instanceof FormData
    if (body !== undefined && !form) headers['Content-Type'] = 'application/json'
    const token = target.embedded ? target.token : useAuthStore.getState().accessToken
    if (auth && token) headers.Authorization = `Bearer ${token}`
    return fetch(url, {
      method,
      headers,
      body: body === undefined ? undefined : form ? body : JSON.stringify(body),
      credentials: 'same-origin',
      signal,
    })
  }

  let response = await send()
  if (response.status === 401 && target.embedded) {
    window.dispatchEvent(new Event('aap:embed-expired'))
  } else if (response.status === 401 && auth && (await refreshSession())) {
    response = await send()
  }
  if (!response.ok) throw await toApiError(response)
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

/** POST and receive a file (exports). Same auth and refresh behavior as `api`. */
export async function apiDownload(
  path: string,
  body: unknown,
): Promise<{ blob: Blob; filename: string }> {
  const target = route(path)
  const send = () => {
    const token = target.embedded ? target.token : useAuthStore.getState().accessToken
    return fetch(target.url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify(body),
      credentials: 'same-origin',
    })
  }
  let response = await send()
  if (response.status === 401 && !target.embedded && (await refreshSession())) {
    response = await send()
  }
  if (!response.ok) throw await toApiError(response)
  const disposition = response.headers.get('content-disposition') ?? ''
  const filename = /filename="([^"]+)"/.exec(disposition)?.[1] ?? 'export'
  return { blob: await response.blob(), filename }
}

/** GET a file (CSV reports). Same auth and refresh behavior as `api`. */
export async function apiGetFile(path: string): Promise<{ blob: Blob; filename: string }> {
  const send = () => {
    const token = useAuthStore.getState().accessToken
    return fetch(`${API_BASE}${path}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      credentials: 'same-origin',
    })
  }
  let response = await send()
  if (response.status === 401 && (await refreshSession())) response = await send()
  if (!response.ok) throw await toApiError(response)
  const disposition = response.headers.get('content-disposition') ?? ''
  const utf8 = /filename\*=UTF-8''([^;]+)/.exec(disposition)?.[1]
  const filename = utf8
    ? decodeURIComponent(utf8)
    : (/filename="([^"]+)"/.exec(disposition)?.[1] ?? 'report.csv')
  return { blob: await response.blob(), filename }
}

/** Hand a blob to the browser as a file download. */
export function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
