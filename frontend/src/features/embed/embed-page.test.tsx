import { act, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { ResourceView } from '@/lib/types'
import { useEmbedStore } from '@/stores/embed-store'
import { jsonBody, jsonResponse, renderWithProviders, urlOf } from '@/test/utils'

import { EmbedPage } from './embed-page'

const fetchMock = vi.fn<typeof fetch>()
const parent = { postMessage: vi.fn() }
const resource: ResourceView = {
  id: 'r1',
  project_id: 'p1',
  slug: 'orders',
  label: 'Orders',
  enabled: true,
  operations: ['GET'],
  primary_key: 'id',
  settings: { default_sort: null, page_size: 25 },
  fields: [
    {
      name: 'status',
      label: 'Status',
      data_type: 'text',
      category: 'text',
      nullable: false,
      editable: false,
      masked: false,
      filterable: true,
      sortable: true,
      searchable: false,
      operators: ['eq'],
    },
  ],
}

beforeEach(() => {
  fetchMock.mockReset()
  parent.postMessage.mockReset()
  vi.stubGlobal('fetch', fetchMock)
  Object.defineProperty(window, 'parent', { configurable: true, value: parent })
  window.history.pushState({}, '', '/embed')
  fetchMock.mockImplementation((input) => {
    const url = urlOf(input)
    if (url.endsWith('/embed/session')) {
      return Promise.resolve(
        jsonResponse(200, {
          access_token: 'embed-session',
          expires_at: '',
          role: 'viewer',
          external_user_name: 'Nadia',
          organization_name: 'Acme',
          resources: [resource],
        }),
      )
    }
    if (url.includes('/records'))
      return Promise.resolve(jsonResponse(200, { items: [], total: 0, page: 1, page_size: 25 }))
    return Promise.resolve(
      jsonResponse(200, { field: 'status', kind: 'category', bucket: null, buckets: [], total: 0 }),
    )
  })
})

afterEach(() => {
  Object.defineProperty(window, 'parent', { configurable: true, value: window })
  window.history.pushState({}, '', '/')
  useEmbedStore.getState().clear()
})

describe('EmbedPage', () => {
  it('opens a session with the browser-reported parent origin and uses the embed API', async () => {
    renderWithProviders([{ path: '/embed', element: <EmbedPage /> }], '/embed')
    expect(parent.postMessage).toHaveBeenCalledWith({ type: 'aap:ready' }, '*')

    act(() => {
      window.dispatchEvent(
        new MessageEvent('message', {
          data: { type: 'aap:init', token: 'one-time' },
          origin: 'https://shop.example.com',
          source: parent as unknown as Window,
        }),
      )
    })
    expect(await screen.findByText('Signed in as Nadia')).toBeInTheDocument()
    const session = fetchMock.mock.calls.find((c) => urlOf(c[0]).endsWith('/embed/session'))
    expect(jsonBody(session?.[1])).toEqual({
      token: 'one-time',
      parent_origin: 'https://shop.example.com',
    })
    await waitFor(() => {
      const records = fetchMock.mock.calls.find((c) => urlOf(c[0]).includes('/records'))
      expect(urlOf(records?.[0])).toContain('/api/v1/embed/resources/r1/records')
      expect(new Headers(records?.[1]?.headers).get('Authorization')).toBe('Bearer embed-session')
    })
  })

  it('ignores messages that do not come from the parent window', async () => {
    renderWithProviders([{ path: '/embed', element: <EmbedPage /> }], '/embed')
    act(() => {
      window.dispatchEvent(
        new MessageEvent('message', {
          data: { type: 'aap:init', token: 'x' },
          origin: 'https://evil.example.com',
          source: window,
        }),
      )
    })
    await new Promise((r) => setTimeout(r, 50))
    expect(fetchMock).not.toHaveBeenCalled()
  })
})
