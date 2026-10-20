import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useAuthStore } from '@/stores/auth-store'
import { jsonResponse } from '@/test/utils'

import { api, ApiError, refreshSession } from './api'
import type { User } from './types'

const user: User = {
  id: 'u1',
  email: 'a@example.com',
  full_name: 'A',
  email_verified: true,
  locale: 'en',
  platform_role: null,
  created_at: '2026-01-01T00:00:00Z',
  two_factor_enabled: false,
}

const fetchMock = vi.fn<typeof fetch>()

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
  useAuthStore.setState({ status: 'authenticated', accessToken: 'old-token', user })
})

function headersOf(call: number): Record<string, string> {
  return (fetchMock.mock.calls[call]?.[1]?.headers ?? {}) as Record<string, string>
}

describe('api client', () => {
  it('sends the bearer token and parses JSON', async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(200, { ok: true }))
    await expect(api('/things')).resolves.toEqual({ ok: true })
    expect(fetchMock.mock.calls[0]?.[0]).toBe('/api/v1/things')
    expect(headersOf(0).Authorization).toBe('Bearer old-token')
  })

  it('omits the token for unauthenticated endpoints', async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(200, {}))
    await api('/auth/login', { method: 'POST', body: {}, auth: false })
    expect(headersOf(0).Authorization).toBeUndefined()
  })

  it('builds query strings and skips empty values', async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(200, []))
    await api('/projects', { query: { organization_id: 'o1', empty: '', missing: undefined } })
    expect(fetchMock.mock.calls[0]?.[0]).toBe('/api/v1/projects?organization_id=o1')
  })

  it('maps the backend error envelope to ApiError', async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse(403, {
        error: {
          code: 'PERMISSION_DENIED',
          message: 'You do not have permission.',
          request_id: 'req_1',
        },
      }),
    )
    const error = await api('/x').catch((e: unknown) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ status: 403, code: 'PERMISSION_DENIED', requestId: 'req_1' })
  })

  it('refreshes once on 401 and retries with the new token', async () => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse(401, { error: { code: 'INVALID_TOKEN', message: 'x' } }))
      .mockResolvedValueOnce(jsonResponse(200, { access_token: 'new-token', user }))
      .mockResolvedValueOnce(jsonResponse(200, { ok: true }))
    await expect(api('/things')).resolves.toEqual({ ok: true })
    expect(fetchMock.mock.calls[1]?.[0]).toBe('/api/v1/auth/refresh')
    expect(headersOf(2).Authorization).toBe('Bearer new-token')
    expect(useAuthStore.getState().accessToken).toBe('new-token')
  })

  it('signs out when refresh fails', async () => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse(401, { error: { code: 'INVALID_TOKEN', message: 'x' } }))
      .mockResolvedValueOnce(
        jsonResponse(401, { error: { code: 'SESSION_EXPIRED', message: 'x' } }),
      )
    await expect(api('/things')).rejects.toMatchObject({ status: 401 })
    expect(useAuthStore.getState()).toMatchObject({ status: 'anonymous', accessToken: null })
  })

  it('shares one refresh request between concurrent callers (refresh tokens rotate)', async () => {
    let resolve: (r: Response) => void = () => undefined
    fetchMock.mockReturnValueOnce(new Promise<Response>((r) => (resolve = r)))
    const a = refreshSession()
    const b = refreshSession()
    resolve(jsonResponse(200, { access_token: 't', user }))
    await expect(Promise.all([a, b])).resolves.toEqual([true, true])
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('reports idle time on refresh, and explains an idle sign-out', async () => {
    localStorage.setItem('aap-last-activity', String(Date.now() - 120_000))
    fetchMock.mockResolvedValueOnce(
      jsonResponse(401, { error: { code: 'SESSION_IDLE', message: 'Signed out.' } }),
    )
    await expect(refreshSession()).resolves.toBe(false)
    const sent = fetchMock.mock.calls[0]?.[1]?.body as string
    const body = JSON.parse(sent) as { idle_seconds: number }
    expect(body.idle_seconds).toBeGreaterThanOrEqual(119)
    expect(useAuthStore.getState()).toMatchObject({ status: 'anonymous', signOutReason: 'idle' })
  })

  it('keeps the idle limit announced by the server', async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse(200, { access_token: 't', user, idle_timeout_seconds: 1800 }),
    )
    await refreshSession()
    expect(useAuthStore.getState()).toMatchObject({ idleTimeoutSeconds: 1800, signOutReason: null })
  })
})
