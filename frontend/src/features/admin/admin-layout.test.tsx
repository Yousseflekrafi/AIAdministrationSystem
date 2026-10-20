import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { User } from '@/lib/types'
import { useAuthStore } from '@/stores/auth-store'
import { renderWithProviders } from '@/test/utils'

import { AdminLayout } from './admin-layout'

const base: User = {
  id: 'u',
  email: 'a@example.com',
  full_name: 'A',
  email_verified: true,
  locale: 'en',
  platform_role: null,
  created_at: '',
  two_factor_enabled: false,
}

const routes = [
  {
    path: '/admin',
    element: <AdminLayout />,
    children: [{ index: true, element: <p>Admin home</p> }],
  },
]

describe('AdminLayout', () => {
  it('refuses customer accounts', () => {
    useAuthStore.setState({ status: 'authenticated', accessToken: 't', user: base })
    renderWithProviders(routes, '/admin')
    expect(
      screen.getByText('The back office is only available to AAP platform staff.'),
    ).toBeInTheDocument()
    expect(screen.queryByText('Admin home')).not.toBeInTheDocument()
  })

  it('opens for platform staff and shows their role', () => {
    useAuthStore.setState({
      status: 'authenticated',
      accessToken: 't',
      user: { ...base, platform_role: 'platform_developer' },
    })
    renderWithProviders(routes, '/admin')
    expect(screen.getByText('Admin home')).toBeInTheDocument()
    expect(screen.getByText('Platform developer')).toBeInTheDocument()
  })
})
