import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useAuthStore } from '@/stores/auth-store'
import { jsonBody, jsonResponse, renderElement, urlOf } from '@/test/utils'

import { InboxPage } from './inbox-page'

const fetchMock = vi.fn<typeof fetch>()
const message = {
  id: 'm1',
  created_at: new Date().toISOString(),
  name: 'Salma Idrissi',
  email: 'salma@shop.example.com',
  company: 'Shop',
  topic: 'sales',
  message: 'We would like a demo.',
  status: 'new',
  read_at: null,
  replied_at: null,
  reply_count: 0,
}
let replies: object[] = []

beforeEach(() => {
  fetchMock.mockReset()
  replies = []
  vi.stubGlobal('fetch', fetchMock)
  useAuthStore.setState({ status: 'authenticated', accessToken: 't', user: null })
  fetchMock.mockImplementation((input, init) => {
    const url = urlOf(input)
    if (url.includes('/stats')) {
      return Promise.resolve(
        jsonResponse(200, {
          days: 30,
          received: [],
          by_topic: [{ name: 'sales', count: 1 }],
          by_status: [],
          unread: 1,
          open: 1,
          avg_first_reply_hours: null,
        }),
      )
    }
    if (url.endsWith('/m1/reply') && init?.method === 'POST') {
      const { body } = jsonBody(init) as { body: string }
      replies = [
        {
          id: 'r',
          created_at: new Date().toISOString(),
          body,
          author_name: 'Super Admin',
          delivered: true,
        },
      ]
      return Promise.resolve(jsonResponse(200, { ...message, status: 'replied', replies }))
    }
    if (url.endsWith('/m1')) {
      const status = replies.length ? 'replied' : 'new'
      return Promise.resolve(jsonResponse(200, { ...message, status, replies }))
    }
    return Promise.resolve(jsonResponse(200, { items: [message], total: 1 }))
  })
})

describe('InboxPage', () => {
  it('shows the message with a copyable email and emails a reply', async () => {
    renderElement(<InboxPage />)
    expect(await screen.findAllByText('salma@shop.example.com')).not.toHaveLength(0)
    expect(screen.getByRole('button', { name: 'Copy email' })).toBeInTheDocument()
    await userEvent.type(
      await screen.findByRole('textbox', { name: /Reply to/ }),
      'See you Tuesday',
    )
    await userEvent.click(screen.getByRole('button', { name: 'Send reply' }))
    await waitFor(() => {
      const call = fetchMock.mock.calls.find((c) => urlOf(c[0]).endsWith('/m1/reply'))
      expect(jsonBody(call?.[1])).toEqual({ body: 'See you Tuesday' })
    })
    expect(await screen.findByText('See you Tuesday')).toBeInTheDocument()
  })
})
