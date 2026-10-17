import { screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useAuthStore } from '@/stores/auth-store'
import { jsonResponse, renderElement, urlOf } from '@/test/utils'

import { ProblemsDialog } from './problems-dialog'

const fetchMock = vi.fn<typeof fetch>()

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
  useAuthStore.setState({ status: 'authenticated', accessToken: 't', user: null })
  fetchMock.mockImplementation(() =>
    Promise.resolve(
      jsonResponse(200, [
        {
          id: 'a1',
          created_at: '2026-10-17T09:30:00Z',
          organization_id: 'o1',
          project_id: 'p1',
          actor_type: 'user',
          actor_user_id: 'u1',
          action: 'record.delete',
          status: 'denied',
          resource_type: 'resource',
          resource_id: 'r1',
          operation: 'DELETE',
          affected_count: null,
          ip_address: '10.0.0.1',
          request_id: 'req-123456789abc',
          details: { reason: 'Operation not allowed for your role' },
          actor_name: 'Viewer Vic',
          actor_email: 'viewer@acme.example.com',
          organization_name: 'Acme',
          project_name: 'Back office',
        },
      ]),
    ),
  )
})

describe('ProblemsDialog', () => {
  it('shows what was denied, in which company, by whom', async () => {
    renderElement(<ProblemsDialog day="2026-10-17" onClose={() => {}} />)
    expect(await screen.findByText('Operation not allowed for your role')).toBeInTheDocument()
    expect(urlOf(fetchMock.mock.calls[0]?.[0])).toContain('/admin/problems?day=2026-10-17')
    expect(screen.getByRole('link', { name: 'Acme' })).toHaveAttribute(
      'href',
      '/admin/organizations/o1',
    )
    expect(screen.getByRole('link', { name: 'Viewer Vic' })).toHaveAttribute(
      'href',
      '/admin/users/u1',
    )
    expect(screen.getByText('Denied')).toBeInTheDocument()
    expect(screen.getByText('Back office')).toBeInTheDocument()
  })
})
