import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api'
import { isEmbedPage } from '@/lib/embed-mode'
import type { Member, Organization, OrgRole } from '@/lib/types'
import { useUiStore } from '@/stores/ui-store'

export function useOrganizations() {
  return useQuery({
    queryKey: ['organizations'],
    queryFn: ({ signal }) => api<Organization[]>('/organizations', { signal }),
    // An embedded panel has no member session and no organization switcher.
    enabled: !isEmbedPage(),
  })
}

/** The organization selected in the switcher, falling back to the first one. */
export function useActiveOrganization(): {
  organization: Organization | undefined
  organizations: Organization[]
  isLoading: boolean
} {
  const { data = [], isLoading } = useOrganizations()
  const activeId = useUiStore((s) => s.activeOrganizationId)
  const organization = data.find((o) => o.id === activeId) ?? data[0]
  return { organization, organizations: data, isLoading }
}

export function useCan(permission: string): boolean {
  const { organization } = useActiveOrganization()
  return organization?.permissions.includes(permission) ?? false
}

export function useCreateOrganization() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: { name: string }) =>
      api<Organization>('/organizations', { method: 'POST', body }),
    onSuccess: async (org) => {
      useUiStore.getState().setActiveOrganization(org.id)
      await queryClient.invalidateQueries({ queryKey: ['organizations'] })
    },
  })
}

/** Require two-factor authentication for every member (owners and admins). */
export function useUpdateOrgSecurity(organizationId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: { require_two_factor: boolean }) =>
      api<Organization>(`/organizations/${organizationId}/security`, { method: 'PUT', body }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['organizations'] }),
  })
}

export function useMembers(organizationId: string | undefined) {
  return useQuery({
    queryKey: ['organizations', organizationId, 'members'],
    queryFn: ({ signal }) =>
      api<Member[]>(`/organizations/${organizationId ?? ''}/members`, { signal }),
    enabled: Boolean(organizationId),
  })
}

export function useAddMember(organizationId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: { email: string; role: OrgRole }) =>
      api<Member>(`/organizations/${organizationId}/members`, { method: 'POST', body }),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ['organizations', organizationId, 'members'] }),
  })
}

export function useUpdateMember(organizationId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, role }: { id: string; role: OrgRole }) =>
      api<Member>(`/organizations/${organizationId}/members/${id}`, {
        method: 'PATCH',
        body: { role },
      }),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ['organizations', organizationId, 'members'] }),
  })
}

export function useRemoveMember(organizationId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) =>
      api<undefined>(`/organizations/${organizationId}/members/${id}`, { method: 'DELETE' }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['organizations'] }),
  })
}
