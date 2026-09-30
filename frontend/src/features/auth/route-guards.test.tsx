import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { useAuthStore } from '@/stores/auth-store'
import { renderWithProviders } from '@/test/utils'

import { RequireAuth } from './route-guards'

const routes = [
  { path: '/auth/login', element: <p>Login screen</p> },
  {
    path: '/app',
    element: (
      <RequireAuth>
        <p>Secret area</p>
      </RequireAuth>
    ),
  },
]

describe('RequireAuth', () => {
  it('redirects anonymous users to login', async () => {
    useAuthStore.setState({ status: 'anonymous', accessToken: null, user: null })
    renderWithProviders(routes, '/app')
    expect(await screen.findByText('Login screen')).toBeInTheDocument()
    expect(screen.queryByText('Secret area')).not.toBeInTheDocument()
  })

  it('waits while the session is being restored', () => {
    useAuthStore.setState({ status: 'unknown', accessToken: null, user: null })
    renderWithProviders(routes, '/app')
    expect(screen.getByLabelText('Loading')).toBeInTheDocument()
  })
})
