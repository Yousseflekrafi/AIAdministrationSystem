import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useAuthStore } from '@/stores/auth-store'
import { jsonResponse, renderWithProviders } from '@/test/utils'

import { ContactPage } from './contact-page'
import { HomePage } from './home-page'
import { PricingPage } from './pricing-page'
import { SiteLayout } from './site-layout'

const fetchMock = vi.fn<typeof fetch>()

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
  useAuthStore.setState({ status: 'anonymous', accessToken: null, user: null })
})

function renderSite(path: string) {
  return renderWithProviders(
    [
      {
        path: '/',
        element: <SiteLayout />,
        children: [
          { index: true, element: <HomePage /> },
          { path: 'pricing', element: <PricingPage /> },
          { path: 'contact', element: <ContactPage /> },
        ],
      },
    ],
    path,
  )
}

describe('public site', () => {
  it('renders the home page with navigation and sign-up calls to action', () => {
    renderSite('/')
    expect(
      screen.getByRole('heading', { level: 1, name: /admin panel your database deserves/i }),
    ).toBeInTheDocument()
    const nav = screen.getByRole('navigation', { name: 'Main' })
    for (const label of ['How it works', 'Pricing', 'Why trust us', 'Contact']) {
      expect(within(nav).getByRole('link', { name: label })).toBeInTheDocument()
    }
    expect(screen.getAllByRole('link', { name: 'Get started' })[0]).toHaveAttribute(
      'href',
      '/auth/register',
    )
  })

  it('offers to open the app when already signed in', () => {
    useAuthStore.setState({ status: 'authenticated' })
    renderSite('/')
    expect(screen.getAllByRole('link', { name: 'Open the app' })[0]).toHaveAttribute('href', '/app')
    expect(screen.queryByRole('link', { name: 'Sign in' })).not.toBeInTheDocument()
  })

  it('switches pricing between monthly and yearly', async () => {
    renderSite('/pricing')
    expect(screen.getByText('$49')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('radio', { name: /Yearly/ }))
    expect(screen.getByText('$41')).toBeInTheDocument()
    expect(screen.queryByText('$49')).not.toBeInTheDocument()
  })

  it('validates and sends the contact form', async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(202, { received: true }))
    renderSite('/contact?topic=security')
    expect(screen.getByRole('combobox', { name: 'Topic' })).toHaveValue('security')

    await userEvent.click(screen.getByRole('button', { name: 'Send message' }))
    expect(await screen.findByText('Please write at least 10 characters.')).toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalled()

    await userEvent.type(screen.getByLabelText('Your name'), 'Salma Idrissi')
    await userEvent.type(screen.getByLabelText('Work email'), 'salma@company.example.com')
    await userEvent.type(screen.getByLabelText('Message'), 'I found something worth reporting.')
    await userEvent.click(screen.getByRole('button', { name: 'Send message' }))

    expect(await screen.findByText('Message sent')).toBeInTheDocument()
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1))
    const url = fetchMock.mock.calls[0]?.[0] as string
    const init = fetchMock.mock.calls[0]?.[1] as RequestInit
    expect(url).toMatch(/\/api\/v1\/contact$/)
    expect(JSON.parse(init.body as string)).toEqual({
      name: 'Salma Idrissi',
      email: 'salma@company.example.com',
      company: '',
      topic: 'security',
      message: 'I found something worth reporting.',
      website: '',
    })
    expect(new Headers(init.headers).get('Authorization')).toBeNull()
  })
})
