import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useAuthStore } from '@/stores/auth-store'
import { jsonResponse, renderWithProviders } from '@/test/utils'

import type { Conversation } from './api'
import { MessengerPage } from './messenger-page'

const fetchMock = vi.fn<typeof fetch>()
const urlOf = (i: unknown) =>
  typeof i === 'string' ? i : i instanceof URL ? i.href : (i as Request).url

const support: Conversation = {
  id: 'c-support',
  kind: 'support',
  organization: { id: 'o1', name: 'Acme' },
  other: {
    id: 'u-owner',
    full_name: 'Acme Owner',
    email: 'owner@acme.example.com',
    platform_role: null,
    org_role: 'owner',
  },
  last_message: null,
  unread: 0,
  can_send: true,
}
const closed: Conversation = {
  ...support,
  id: 'c-company',
  kind: 'company',
  other: {
    id: 'u2',
    full_name: 'Former Colleague',
    email: 'f@acme.example.com',
    platform_role: null,
    org_role: null,
  },
  can_send: false,
}

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
  useAuthStore.setState({
    status: 'authenticated',
    accessToken: 't',
    user: {
      id: 'me',
      email: 'superadmin@aap.example.com',
      full_name: 'Super Admin',
      email_verified: true,
      locale: 'en',
      platform_role: 'super_admin',
      two_factor_enabled: false,
      created_at: '',
    },
  })
  fetchMock.mockImplementation((input, init) => {
    const url = urlOf(input)
    if (url === '/api/v1/messages/conversations')
      return Promise.resolve(jsonResponse(200, [support, closed]))
    if (url.endsWith('/c-support/messages') && init?.method === 'POST') {
      const body = JSON.parse(init.body as string) as { body: string }
      return Promise.resolve(
        jsonResponse(201, {
          id: 'm2',
          conversation_id: 'c-support',
          sender_id: 'me',
          body: body.body,
          created_at: '2026-10-14T10:00:00Z',
          two_factor_enabled: false,
        }),
      )
    }
    if (url.endsWith('/c-support/messages'))
      return Promise.resolve(
        jsonResponse(200, [
          {
            id: 'm1',
            conversation_id: 'c-support',
            sender_id: 'u-owner',
            body: '<img src=x onerror=alert(1)> help',
            created_at: '2026-10-14T09:00:00Z',
          },
        ]),
      )
    if (url.endsWith('/messages')) return Promise.resolve(jsonResponse(200, []))
    return Promise.resolve(jsonResponse(204, null))
  })
})

describe('MessengerPage', () => {
  it('shows support chats on their own background and renders messages as plain text', async () => {
    const { container } = renderWithProviders(
      [{ path: '/messages', element: <MessengerPage /> }],
      '/messages',
    )
    await userEvent.click(await screen.findByText('Acme Owner'))
    expect(await screen.findByText('<img src=x onerror=alert(1)> help')).toBeInTheDocument()
    expect(container.querySelector('img')).toBeNull()
    expect(screen.getAllByText('Support · Acme').length).toBeGreaterThan(0)
    expect(container.querySelector('[aria-live="polite"]')?.className).toContain('bg-warning')

    await userEvent.type(screen.getByLabelText('Write a message…'), 'On it{Enter}')
    expect(await screen.findByText('On it')).toBeInTheDocument()
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(
          ([, i]) => i?.method === 'POST' && (i.body as string).includes('On it'),
        ),
      ).toBe(true),
    )
  })

  it('makes closed conversations read-only', async () => {
    renderWithProviders([{ path: '/messages', element: <MessengerPage /> }], '/messages')
    await userEvent.click(await screen.findByText('Former Colleague'))
    expect(await screen.findByText(/This conversation is closed/)).toBeInTheDocument()
    expect(screen.queryByLabelText('Write a message…')).not.toBeInTheDocument()
  })
})
