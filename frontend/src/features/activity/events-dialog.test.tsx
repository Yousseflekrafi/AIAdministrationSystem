import { screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useAuthStore } from '@/stores/auth-store'
import { useUiStore } from '@/stores/ui-store'
import i18n from '@/i18n'
import { jsonResponse, renderElement, urlOf } from '@/test/utils'

import { EventsDialog } from './events-dialog'
import { explainEvent } from './explain'

const fetchMock = vi.fn<typeof fetch>()

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
  useAuthStore.setState({ status: 'authenticated', accessToken: 't', user: null })
  useUiStore.setState({ activeOrganizationId: 'o1' })
  fetchMock.mockImplementation((input) => {
    const url = urlOf(input)
    if (url.endsWith('/organizations')) {
      return Promise.resolve(
        jsonResponse(200, [
          { id: 'o1', name: 'Acme', slug: 'acme', role: 'owner', status: 'active' },
        ]),
      )
    }
    return Promise.resolve(
      jsonResponse(200, [
        {
          id: 'e1',
          at: '2026-10-14T16:46:00Z',
          action: 'connection.test',
          status: 'failure',
          resource_id: 'c1',
          resource_label: null,
          record_id: null,
          affected_count: null,
          actor_user_id: 'u1',
          actor_name: 'Acme Owner',
          actor_kind: 'user',
          resource_type: 'database_connection',
          target_label: 'Demo database (demo-db:5432/demo)',
          reason: 'auth_failed',
          details: { status: 'auth_failed' },
          ip_address: '172.19.0.8',
          request_id: 'req_20d92a4f1234',
        },
      ]),
    )
  })
})

describe('explainEvent', () => {
  const t = i18n.t.bind(i18n)
  it('explains provider failures by their recorded cause', () => {
    const why = explainEvent(t, {
      action: 'ai.ask',
      status: 'failure',
      reason: 'model_unavailable',
      details: { cause: 'timeout' },
    })
    expect(why?.what).toMatch(/did not answer in time/)
    expect(why?.fix).toMatch(/AI model/)
  })
  it('stays quiet for successes and falls back for unknown reasons', () => {
    expect(explainEvent(t, { action: 'records.create', status: 'success' })).toBeNull()
    expect(
      explainEvent(t, { action: 'x', status: 'denied', reason: 'SOMETHING_NEW' })?.what,
    ).toMatch(/refused/)
  })
})

describe('EventsDialog', () => {
  it('names the target and says what went wrong and what to do', async () => {
    renderElement(
      <EventsDialog
        filters={{ scope: 'all', day: '2026-10-14', outcome: 'problem' }}
        title="Problems on Oct 14"
        onClose={() => {}}
      />,
    )
    expect(await screen.findByText(/Demo database \(demo-db:5432\/demo\)/)).toBeInTheDocument()
    expect(screen.getByText(/refused the username or password/)).toBeInTheDocument()
    expect(screen.getByText(/Update the connection's credentials/)).toBeInTheDocument()
    const call = fetchMock.mock.calls.map((c) => urlOf(c[0])).find((u) => u.includes('/activity'))
    expect(call).toContain('day=2026-10-14')
    expect(call).toContain('outcome=problem')
  })
})
