import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useAuthStore } from '@/stores/auth-store'
import { jsonResponse, renderWithProviders } from '@/test/utils'

import { AdminUserDetailPage } from './user-detail-page'

const fetchMock = vi.fn<typeof fetch>()
const urlOf = (i: unknown) =>
  typeof i === 'string' ? i : i instanceof URL ? i.href : (i as Request).url
const event = (id: string, action: string) => ({
  id,
  created_at: '2026-10-14T09:00:00Z',
  organization_id: null,
  project_id: null,
  actor_type: 'user',
  actor_user_id: 'u1',
  action,
  status: 'success',
  resource_type: null,
  resource_id: null,
  operation: null,
  affected_count: null,
  ip_address: '10.0.0.1',
  request_id: 'req_1',
  details: {},
})

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
  vi.stubGlobal(
    'URL',
    Object.assign(URL, { createObjectURL: () => 'blob:x', revokeObjectURL: () => undefined }),
  )
  useAuthStore.setState({ status: 'authenticated', accessToken: 't', user: null })
  fetchMock.mockImplementation((input) => {
    const url = urlOf(input)
    if (url === '/api/v1/admin/me')
      return Promise.resolve(
        jsonResponse(200, {
          platform_role: 'platform_developer',
          permissions: ['platform.audit.read'],
        }),
      )
    if (url.startsWith('/api/v1/admin/users/u1/history/export'))
      return Promise.resolve(
        new Response('a,b', {
          status: 200,
          headers: { 'content-disposition': 'attachment; filename="history-u1.xlsx"' },
        }),
      )
    if (url.startsWith('/api/v1/admin/users/u1/history'))
      return Promise.resolve(
        jsonResponse(200, {
          items: [event('e1', 'records.update'), event('e2', 'auth.login')],
          total: 2,
          limit: 50,
          offset: 0,
        }),
      )
    if (url === '/api/v1/admin/users/u1')
      return Promise.resolve(
        jsonResponse(200, {
          id: 'u1',
          email: 'dev@acme.example.com',
          full_name: 'Acme Developer',
          email_verified: true,
          is_active: true,
          deleted_at: null,
          platform_role: null,
          created_at: '2026-10-01T00:00:00Z',
          last_login_at: null,
          active_sessions: 1,
          memberships: [
            {
              organization_id: 'o1',
              organization_name: 'Acme',
              role: 'developer',
              joined_at: '2026-10-01T00:00:00Z',
            },
          ],
          activity: [{ date: '2026-10-14', succeeded: 2, problems: 0 }],
        }),
      )
    return Promise.resolve(jsonResponse(404, { error: { code: 'NOT_FOUND', message: 'x' } }))
  })
})

describe('AdminUserDetailPage', () => {
  it('exports only the ticked rows, and hides delete from platform developers', async () => {
    renderWithProviders(
      [{ path: '/admin/users/:userId', element: <AdminUserDetailPage /> }],
      '/admin/users/u1',
    )
    expect(await screen.findByText('records.update')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Delete user' })).not.toBeInTheDocument()
    await userEvent.click(screen.getByLabelText('records.update'))
    await userEvent.click(screen.getByRole('button', { name: /Export selected \(1\)/ }))
    await waitFor(() => {
      const call = fetchMock.mock.calls.find(([u]) => urlOf(u).includes('/history/export'))
      expect(call).toBeDefined()
      expect(JSON.parse(call?.[1]?.body as string)).toMatchObject({ format: 'xlsx', ids: ['e1'] })
    })
  })
})
