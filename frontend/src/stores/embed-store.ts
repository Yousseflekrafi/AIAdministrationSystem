import { create } from 'zustand'

import type { OrgRole, ResourceView } from '@/lib/types'

/**
 * The embedded panel's session (inside a customer's iframe). Memory only: the token
 * never touches storage, and it is unrelated to a member's AAP session.
 */
interface EmbedState {
  token: string | null
  role: OrgRole | null
  externalUserName: string | null
  organizationName: string | null
  resources: ResourceView[]
  expiresAt: string | null
  start: (session: {
    access_token: string
    role: OrgRole
    external_user_name: string
    organization_name: string
    resources: ResourceView[]
    expires_at: string
  }) => void
  clear: () => void
}

export const useEmbedStore = create<EmbedState>()((set) => ({
  token: null,
  role: null,
  externalUserName: null,
  organizationName: null,
  resources: [],
  expiresAt: null,
  start: (s) =>
    set({
      token: s.access_token,
      role: s.role,
      externalUserName: s.external_user_name,
      organizationName: s.organization_name,
      resources: s.resources,
      expiresAt: s.expires_at,
    }),
  clear: () =>
    set({
      token: null,
      role: null,
      externalUserName: null,
      organizationName: null,
      resources: [],
      expiresAt: null,
    }),
}))
