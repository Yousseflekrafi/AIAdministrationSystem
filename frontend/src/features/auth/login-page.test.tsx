import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useAuthStore } from '@/stores/auth-store'
import { jsonResponse, renderWithProviders } from '@/test/utils'

import { LoginPage } from './login-page'

const fetchMock = vi.fn<typeof fetch>()

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
  useAuthStore.setState({ status: 'anonymous', accessToken: null, user: null })
})

function renderLogin() {
  return renderWithProviders(
    [
      { path: '/auth/login', element: <LoginPage /> },
      { path: '/app', element: <p>App home</p> },
    ],
    '/auth/login',
  )
}

describe('LoginPage', () => {
  it('validates input before calling the API', async () => {
    renderLogin()
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('Enter a valid email address.')).toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('shows the server error with its request ID', async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse(401, {
        error: {
          code: 'INVALID_CREDENTIALS',
          message: 'Invalid email or password.',
          request_id: 'req_abc',
        },
      }),
    )
    renderLogin()
    await userEvent.type(screen.getByLabelText('Email'), 'a@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'wrong-password')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('Invalid email or password.')).toBeInTheDocument()
    expect(screen.getByText('Request ID: req_abc')).toBeInTheDocument()
  })

  it('stores the session and navigates into the app', async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse(200, {
        access_token: 'tok',
        token_type: 'bearer',
        expires_at: '2026-01-01T00:15:00Z',
        user: {
          id: 'u',
          email: 'a@example.com',
          full_name: 'A',
          email_verified: true,
          locale: 'en',
          created_at: '',
        },
      }),
    )
    renderLogin()
    await userEvent.type(screen.getByLabelText('Email'), 'a@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'correct-horse-battery')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('App home')).toBeInTheDocument()
    await waitFor(() => expect(useAuthStore.getState().accessToken).toBe('tok'))
    const [, init] = fetchMock.mock.calls[0] ?? []
    expect(JSON.parse(init?.body as string)).toEqual({
      email: 'a@example.com',
      password: 'correct-horse-battery',
    })
  })
})
