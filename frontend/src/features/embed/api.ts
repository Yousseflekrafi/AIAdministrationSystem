import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { OrgRole } from '@/lib/types'

export interface EmbedKey {
  id: string
  name: string
  key_prefix: string
  role: OrgRole
  resource_ids: string[]
  allowed_origins: string[]
  created_at: string
  last_used_at: string | null
  revoked_at: string | null
}

export function useEmbedKeys(organizationId: string | undefined) {
  return useQuery({
    queryKey: ['embed-keys', organizationId],
    queryFn: ({ signal }) =>
      api<EmbedKey[]>(`/organizations/${organizationId ?? ''}/embed-keys`, { signal }),
    enabled: Boolean(organizationId),
  })
}

export function useCreateEmbedKey(organizationId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: {
      name: string
      role: OrgRole
      resource_ids: string[]
      allowed_origins: string[]
    }) =>
      api<EmbedKey & { secret: string }>(`/organizations/${organizationId}/embed-keys`, {
        method: 'POST',
        body,
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['embed-keys', organizationId] }),
  })
}

export function useRevokeEmbedKey(organizationId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (keyId: string) =>
      api<undefined>(`/organizations/${organizationId}/embed-keys/${keyId}`, { method: 'DELETE' }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['embed-keys', organizationId] }),
  })
}

export function previewToken(organizationId: string, keyId: string) {
  return api<{ token: string; expires_at: string }>(
    `/organizations/${organizationId}/embed-keys/${keyId}/preview`,
    { method: 'POST' },
  )
}
