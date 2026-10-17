import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { ResourceView } from '@/lib/types'
import { useAuthStore } from '@/stores/auth-store'
import { jsonBody, jsonResponse, renderElement, urlOf } from '@/test/utils'

import { AskPanel } from './ask-panel'

const fetchMock = vi.fn<typeof fetch>()
const resource: ResourceView = {
  id: 'r1',
  project_id: 'p1',
  slug: 'users',
  label: 'Users',
  enabled: true,
  operations: ['GET', 'PUT'],
  primary_key: 'id',
  settings: { default_sort: null, page_size: 25 },
  fields: [
    {
      name: 'name',
      label: 'Name',
      data_type: 'text',
      category: 'text',
      nullable: false,
      editable: true,
      masked: false,
      filterable: true,
      sortable: true,
      searchable: true,
      operators: ['eq'],
    },
    {
      name: 'country',
      label: 'Country',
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
const intent = {
  intent: 'query',
  resource: 'users',
  operation: 'GET',
  fields: ['name'],
  filters: [{ field: 'country', operator: 'eq', value: 'Morocco' }],
  sort: [{ field: 'name', direction: 'asc' }],
  limit: 10,
  values: {},
  group_by: null,
  bucket: null,
  metric: 'count',
  value_field: null,
  reason: null,
}

function answerWith(body: object) {
  fetchMock.mockImplementation((input) => {
    const url = urlOf(input)
    if (url.endsWith('/ai/status'))
      return Promise.resolve(jsonResponse(200, { provider: 'ollama', model: 'm', available: true }))
    if (url.endsWith('/ai/ask')) return Promise.resolve(jsonResponse(200, body))
    return Promise.resolve(jsonResponse(404, {}))
  })
}

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
  useAuthStore.setState({ status: 'authenticated', accessToken: 't', user: null })
})

describe('AskPanel', () => {
  it('shows the interpretation and results, and applies them to the table', async () => {
    answerWith({
      kind: 'records',
      message: null,
      intent,
      fields: ['name'],
      aggregate: null,
      proposal: null,
      model: 'm',
      records: {
        items: [{ id: '1', values: { name: 'Salma' } }],
        total: 1,
        page: 1,
        page_size: 10,
      },
    })
    const onApply = vi.fn()
    renderElement(<AskPanel resource={resource} onApply={onApply} onReview={vi.fn()} />)
    await userEvent.type(screen.getByRole('textbox'), 'customers in Morocco')
    await userEvent.click(screen.getByRole('button', { name: 'Ask' }))
    // Default view: a highlighted summary in words, with an ordered list of results.
    const summary = await screen.findByRole('region', { name: 'Answer' })
    expect(summary).toHaveTextContent('Found 1 matching')
    expect(summary).toHaveTextContent('Country equals Morocco')
    expect(screen.getByText('Salma')).toBeInTheDocument()
    // Switch to the table view.
    await userEvent.click(screen.getByRole('radio', { name: 'Table' }))
    expect(screen.queryByRole('region', { name: 'Answer' })).toBeNull()
    expect(screen.getByRole('table')).toHaveTextContent('Salma')
    const call = fetchMock.mock.calls.find((c) => urlOf(c[0]).endsWith('/ai/ask'))
    expect(jsonBody(call?.[1])).toEqual({ question: 'customers in Morocco' })
    await userEvent.click(screen.getByRole('button', { name: 'Apply to table' }))
    expect(onApply).toHaveBeenCalledWith({
      filters: intent.filters,
      sort: { field: 'name', direction: 'asc' },
    })
  })

  it('explains refusals', async () => {
    answerWith({
      kind: 'refused',
      message: "Unknown field 'salary'.",
      intent,
      records: null,
      fields: [],
      aggregate: null,
      proposal: null,
      model: 'm',
    })
    renderElement(<AskPanel resource={resource} onApply={vi.fn()} onReview={vi.fn()} />)
    await userEvent.click(screen.getByRole('button', { name: /How many users are there/ }))
    expect(await screen.findByText('Not allowed')).toBeInTheDocument()
    expect(screen.getByText("Unknown field 'salary'.")).toBeInTheDocument()
  })

  it('turns proposals into a prefilled form, never a write', async () => {
    const match = { id: '12', values: { name: 'Amina', country: 'Morocco' } }
    answerWith({
      kind: 'proposal',
      message: null,
      intent: { ...intent, intent: 'mutation', operation: 'PUT' },
      records: null,
      fields: [],
      aggregate: null,
      model: 'm',
      proposal: {
        operation: 'PUT',
        values: { name: 'Amina B.' },
        matches: [match],
        total_matches: 1,
      },
    })
    const onReview = vi.fn()
    renderElement(<AskPanel resource={resource} onApply={vi.fn()} onReview={onReview} />)
    await userEvent.type(screen.getByRole('textbox'), 'rename user 12')
    await userEvent.click(screen.getByRole('button', { name: 'Ask' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Open prefilled edit' }))
    expect(onReview).toHaveBeenCalledWith({ record: match, values: { name: 'Amina B.' } })
    await waitFor(() =>
      expect(fetchMock.mock.calls.every((c) => (c[1]?.method ?? 'GET') !== 'PUT')).toBe(true),
    )
  })
})
