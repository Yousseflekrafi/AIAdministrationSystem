import { screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { jsonResponse, renderElement } from '@/test/utils'

import { ReviewsSection } from './reviews-section'

const fetchMock = vi.fn<typeof fetch>()

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
})

describe('ReviewsSection', () => {
  it('is hidden until a review is approved (no invented reviews)', async () => {
    fetchMock.mockResolvedValue(jsonResponse(200, { items: [], count: 0, average: null }))
    const { container } = renderElement(<ReviewsSection />)
    await waitFor(() => expect(fetchMock).toHaveBeenCalled())
    expect(container.querySelector('#reviews')).toBeNull()
  })

  it('shows approved reviews with rating, name and company', async () => {
    fetchMock.mockResolvedValue(
      jsonResponse(200, {
        items: [
          {
            id: 'r1',
            rating: 4,
            title: 'Live in one afternoon',
            body: 'The whole team had a safe back office the same day.',
            display_name: 'Youssef L., operations',
            company: 'Acme',
            published_at: '2026-10-17T17:00:00Z',
          },
        ],
        count: 1,
        average: 4,
      }),
    )
    renderElement(<ReviewsSection />)
    expect(await screen.findByText('Live in one afternoon')).toBeInTheDocument()
    expect(screen.getByText('Youssef L., operations')).toBeInTheDocument()
    expect(screen.getByText(/Acme/)).toBeInTheDocument()
    expect(screen.getByText('4 out of 5 from 1 verified company reviews.')).toBeInTheDocument()
  })
})
