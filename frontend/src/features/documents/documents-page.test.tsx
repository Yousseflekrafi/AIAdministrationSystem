import { screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useAuthStore } from '@/stores/auth-store'
import { useUiStore } from '@/stores/ui-store'
import { jsonResponse, renderWithProviders, urlOf } from '@/test/utils'

import { DocumentsPage } from './documents-page'

const fetchMock = vi.fn<typeof fetch>()

function setup(role: string) {
  fetchMock.mockImplementation((input) => {
    const url = urlOf(input)
    if (url.endsWith('/organizations')) {
      return Promise.resolve(
        jsonResponse(200, [{ id: 'o1', name: 'Acme', slug: 'acme', role, status: 'active' }]),
      )
    }
    if (url.includes('/documents')) {
      return Promise.resolve(
        jsonResponse(200, {
          items: [
            {
              id: 'd1',
              created_at: '2026-10-17T10:00:00Z',
              updated_at: '2026-10-17T10:00:00Z',
              organization_id: 'o1',
              organization_name: null,
              folder: 'Contracts/2026',
              title: 'Supplier contract',
              description: null,
              tags: ['legal'],
              filename: 'contract.pdf',
              content_type: 'application/pdf',
              size_bytes: 245_000,
              source: 'upload',
              uploaded_by: 'someone-else',
              uploaded_by_name: 'Acme Admin',
            },
          ],
          folders: ['Contracts', 'Contracts/2026'],
          tags: ['legal'],
          total_bytes: 245_000,
        }),
      )
    }
    return Promise.resolve(jsonResponse(200, []))
  })
}

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
  useAuthStore.setState({ status: 'authenticated', accessToken: 't', user: null })
  useUiStore.setState({ activeOrganizationId: 'o1' })
})

describe('DocumentsPage', () => {
  it('shows shared files with folders; a viewer can download but not upload or delete', async () => {
    setup('viewer')
    renderWithProviders([{ path: '/', element: <DocumentsPage /> }], '/?tab=files')
    expect(await screen.findByText('Supplier contract')).toBeInTheDocument()
    expect(screen.getByText('245 KB')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Download Supplier contract/ })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Upload a file' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Delete' })).toBeNull()
  })

  it('lets an owner upload and manage files', async () => {
    setup('owner')
    renderWithProviders([{ path: '/', element: <DocumentsPage /> }], '/?tab=files')
    expect(await screen.findByText('Supplier contract')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Upload a file' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Delete' })).toBeInTheDocument()
  })
})
