import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useAuthStore } from '@/stores/auth-store'
import { jsonResponse, renderElement, urlOf } from '@/test/utils'

import type { ResourceOverview } from './overview-api'
import { ResourceBrowser } from './resource-browser'

const fetchMock = vi.fn<typeof fetch>()
const points = Array.from({ length: 14 }, (_, i) => ({
  date: `2026-10-${String(i + 4).padStart(2, '0')}`,
  count: i,
}))

function card(overrides: Partial<ResourceOverview>): ResourceOverview {
  return {
    id: 'r1',
    project_id: 'p1',
    project_name: 'Back office',
    slug: 'orders',
    label: 'Orders',
    operations: ['GET'],
    access_level: 'read_only',
    can_export: false,
    record_count: 1284,
    trend: { field: 'created_at', points, this_week: 70, last_week: 50, change_pct: 40 },
    status: { field: 'status', items: [{ value: 'pending', count: 4 }] },
    last_activity: {
      action: 'records.update',
      at: new Date().toISOString(),
      actor_user_id: 'u2',
      actor_name: 'Sara',
      actor_kind: 'user',
    },
    error: null,
    ...overrides,
  }
}

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
  useAuthStore.setState({ status: 'authenticated', accessToken: 't', user: null })
  fetchMock.mockImplementation((input) => {
    const url = urlOf(input)
    if (url.endsWith('/organizations')) {
      return Promise.resolve(
        jsonResponse(200, [
          {
            id: 'o1',
            name: 'Acme',
            slug: 'acme',
            status: 'active',
            role: 'viewer',
            permissions: [],
            created_at: '',
          },
        ]),
      )
    }
    if (url.includes('/data/overview')) {
      return Promise.resolve(
        jsonResponse(200, [
          card({}),
          card({
            id: 'r2',
            slug: 'products',
            label: 'Products',
            operations: ['GET', 'POST', 'PUT', 'DELETE'],
            access_level: 'full',
            can_export: true,
            trend: null,
            status: null,
            last_activity: null,
          }),
        ]),
      )
    }
    return Promise.resolve(jsonResponse(404, {}))
  })
})

describe('ResourceBrowser', () => {
  it('shows live numbers, one access label and role-gated quick actions', async () => {
    renderElement(<ResourceBrowser mode="data" />)
    const orders = (await screen.findByText('Orders')).closest('a') as HTMLElement
    expect(within(orders).getByText('1,284')).toBeInTheDocument()
    expect(within(orders).getByText(/pending/)).toBeInTheDocument()
    expect(within(orders).getByText('+40%')).toBeInTheDocument()
    expect(within(orders).getByText('Read only')).toBeInTheDocument()
    expect(within(orders).getByText(/Updated .* by Sara/)).toBeInTheDocument()
    // Read-only, no export: only "Ask AI" is offered.
    expect(within(orders).queryByRole('button', { name: /New/ })).not.toBeInTheDocument()
    expect(within(orders).queryByRole('button', { name: /Export/ })).not.toBeInTheDocument()
    expect(within(orders).getByRole('button', { name: /Ask AI/ })).toBeInTheDocument()

    const products = screen.getByText('Products').closest('a') as HTMLElement
    expect(within(products).getByText('Full access')).toBeInTheDocument()
    expect(within(products).getByRole('button', { name: /New/ })).toBeInTheDocument()
    expect(within(products).getByRole('button', { name: /Export/ })).toBeInTheDocument()
  })

  it('filters and switches to a table view', async () => {
    renderElement(<ResourceBrowser mode="data" />)
    await screen.findByText('Orders')
    await userEvent.type(screen.getByRole('searchbox'), 'prod')
    expect(screen.queryByText('Orders')).not.toBeInTheDocument()
    expect(screen.getByText('1 resources')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('radio', { name: 'Table' }))
    expect(screen.getByRole('columnheader', { name: 'Last change' })).toBeInTheDocument()
  })
})
