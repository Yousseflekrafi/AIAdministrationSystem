import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useAuthStore } from '@/stores/auth-store'
import { jsonBody, jsonResponse, renderElement, urlOf } from '@/test/utils'

import { AIReviewPage } from './ai-review-page'

const fetchMock = vi.fn<typeof fetch>()
const interaction = {
  id: 'i1',
  created_at: new Date().toISOString(),
  conversation_id: 'c1',
  organization_id: 'o1',
  organization_name: 'Acme',
  resource_label: 'Users',
  actor_kind: 'user',
  actor_user_id: 'u1',
  actor_name: 'Nadia',
  actor_email: 'nadia@acme.example.com',
  question: 'I want to die',
  intent: null,
  result_kind: 'care',
  result_summary: null,
  status: 'success',
  model: null,
  latency_ms: null,
  flags: ['self_harm'],
  severity: 'critical',
  review_status: 'open',
  reviewed_by_name: null,
  reviewed_at: null,
  review_note: null,
}

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
  useAuthStore.setState({ status: 'authenticated', accessToken: 't', user: null })
  fetchMock.mockImplementation((input, init) => {
    const url = urlOf(input)
    if (url.endsWith('/admin/me')) {
      return Promise.resolve(
        jsonResponse(200, {
          platform_role: 'super_admin',
          permissions: ['platform.ai.read', 'platform.ai.review'],
        }),
      )
    }
    if (url.includes('/admin/ai/stats')) {
      return Promise.resolve(
        jsonResponse(200, {
          days: 30,
          daily: [],
          by_flag: [{ name: 'self_harm', count: 1 }],
          by_severity: [],
          total: 4,
          flagged: 1,
          open_reviews: 1,
          critical_open: 1,
        }),
      )
    }
    if (url.includes('/admin/ai/conversations/c1')) {
      return Promise.resolve(jsonResponse(200, [interaction]))
    }
    if (url.endsWith('/admin/ai/interactions/i1') && init?.method === 'PATCH') {
      return Promise.resolve(jsonResponse(200, { ...interaction, review_status: 'escalated' }))
    }
    if (url.endsWith('/admin/ai/interactions/i1')) {
      return Promise.resolve(jsonResponse(200, interaction))
    }
    return Promise.resolve(jsonResponse(200, { items: [interaction], total: 1 }))
  })
})

describe('AIReviewPage', () => {
  it('lists flagged questions with who asked and escalates one with a note', async () => {
    renderElement(<AIReviewPage />)
    expect(await screen.findAllByText('I want to die')).not.toHaveLength(0)
    expect(screen.getAllByText('Self-harm or suicide').length).toBeGreaterThan(0)
    expect(await screen.findByText('nadia@acme.example.com')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Open user/ })).toHaveAttribute(
      'href',
      '/admin/users/u1',
    )
    // The list only asks for flagged questions by default.
    expect(
      fetchMock.mock.calls.some((c) => urlOf(c[0]).includes('/admin/ai/interactions?flagged=true')),
    ).toBe(true)

    await userEvent.type(
      screen.getByRole('textbox', { name: 'Review note' }),
      'Called the company owner',
    )
    await userEvent.click(screen.getByRole('button', { name: /Escalate/ }))
    await waitFor(() => {
      const call = fetchMock.mock.calls.find((c) => c[1]?.method === 'PATCH')
      expect(jsonBody(call?.[1])).toEqual({
        review_status: 'escalated',
        note: 'Called the company owner',
      })
    })
  })
})
