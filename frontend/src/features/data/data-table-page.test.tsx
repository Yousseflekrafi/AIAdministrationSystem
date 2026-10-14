import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { ResourceView } from '@/lib/types'
import { useAuthStore } from '@/stores/auth-store'
import { jsonResponse, renderWithProviders } from '@/test/utils'

import { DataTablePage } from './data-table-page'

const fetchMock = vi.fn<typeof fetch>()

function urlOf(input: unknown): string {
  if (typeof input === 'string') return input
  if (input instanceof URL) return input.href
  return (input as Request).url
}

function view(operations: ResourceView['operations'], masked: boolean): ResourceView {
  return {
    id: 'r1',
    project_id: 'p1',
    slug: 'users',
    label: 'Users',
    enabled: true,
    operations,
    primary_key: 'id',
    settings: { default_sort: null, page_size: 25 },
    fields: [
      {
        name: 'name',
        label: 'Name',
        data_type: 'text',
        category: 'text',
        nullable: false,
        editable: operations.includes('PUT'),
        masked: false,
        filterable: true,
        sortable: true,
        searchable: true,
        operators: ['eq', 'contains'],
      },
      {
        name: 'email',
        label: 'Email',
        data_type: 'text',
        category: 'text',
        nullable: false,
        editable: false,
        masked,
        filterable: !masked,
        sortable: !masked,
        searchable: false,
        operators: masked ? [] : ['eq'],
      },
    ],
  }
}

const page = {
  items: [
    { id: '1', values: { name: 'John Smith', email: 'j***@example.com' } },
    { id: '2', values: { name: 'Sarah Martin', email: 's***@example.com' } },
  ],
  total: 2,
  page: 1,
  page_size: 25,
}

function route(resource: ResourceView) {
  fetchMock.mockImplementation((input) => {
    const url = urlOf(input)
    if (url.startsWith('/api/v1/resources/r1/records/aggregate'))
      return Promise.resolve(
        jsonResponse(200, {
          field: 'name',
          kind: 'category',
          bucket: null,
          buckets: [{ key: 'John Smith', count: 1 }],
          total: 2,
        }),
      )
    if (url.startsWith('/api/v1/resources/r1/records'))
      return Promise.resolve(jsonResponse(200, page))
    if (url === '/api/v1/resources/r1') return Promise.resolve(jsonResponse(200, resource))
    return Promise.resolve(jsonResponse(404, { error: { code: 'NOT_FOUND', message: 'x' } }))
  })
  return renderWithProviders(
    [{ path: '/app/data/:resourceId', element: <DataTablePage /> }],
    '/app/data/r1',
  )
}

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
  useAuthStore.setState({ status: 'authenticated', accessToken: 't', user: null })
})

describe('DataTablePage', () => {
  it('shows a read-only, masked table for analysts and viewers', async () => {
    route(view(['GET'], true))
    expect(await screen.findByText('John Smith')).toBeInTheDocument()
    expect(screen.getByText('Read-only for your role')).toBeInTheDocument()
    // Insights chart: masked fields are never offered for charting.
    expect(await screen.findByText('Records by Name')).toBeInTheDocument()
    const chartBy = screen.getByLabelText('Chart by')
    expect(within(chartBy).queryByText('Email')).not.toBeInTheDocument()
    expect(screen.getAllByLabelText('Masked for your role')).toHaveLength(2)
    expect(screen.queryByRole('button', { name: /Add record/ })).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Edit record')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Select all')).not.toBeInTheDocument()
    // Masked columns are not sortable.
    expect(
      within(screen.getAllByRole('columnheader')[1] as HTMLElement).queryByRole('button'),
    ).not.toBeInTheDocument()
  })

  it('offers create, edit, delete and selection when the role allows them', async () => {
    route(view(['GET', 'POST', 'PUT', 'DELETE'], false))
    expect(await screen.findByText('John Smith')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Add record/ })).toBeInTheDocument()
    expect(screen.getAllByLabelText('Edit record')).toHaveLength(2)
    expect(screen.getAllByLabelText('Delete record')).toHaveLength(2)
    await userEvent.click(screen.getAllByLabelText('Select row')[0] as HTMLElement)
    expect(screen.getByRole('button', { name: /Delete selected/ })).toBeInTheDocument()
  })

  it('sends sorting and filters to the server', async () => {
    route(view(['GET'], false))
    await screen.findByText('John Smith')
    await userEvent.click(screen.getByRole('button', { name: /Name/ }))
    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([u]) => urlOf(u).includes('sort=name'))).toBe(true),
    )
    await userEvent.click(screen.getByRole('button', { name: /Filters/ }))
    await userEvent.click(screen.getByRole('button', { name: /Add filter/ }))
    await userEvent.type(screen.getByLabelText('Value'), 'Smith')
    await userEvent.click(screen.getByRole('button', { name: 'Apply' }))
    await waitFor(() => {
      const last = urlOf(fetchMock.mock.calls.at(-1)?.[0])
      expect(decodeURIComponent(last)).toContain('"field":"name","operator":"eq","value":"Smith"')
    })
  })
})
