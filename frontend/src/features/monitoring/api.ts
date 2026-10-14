import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { ConnectionHealth, Monitoring } from '@/lib/types'

export function useMonitoring(organizationId: string | undefined, enabled: boolean) {
  return useQuery({
    queryKey: ['monitoring', organizationId],
    queryFn: ({ signal }) =>
      api<Monitoring>(`/organizations/${organizationId ?? ''}/monitoring`, { signal }),
    enabled: Boolean(organizationId) && enabled,
    refetchInterval: 60_000,
  })
}

export function useCheckConnections(organizationId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () =>
      api<ConnectionHealth[]>(`/organizations/${organizationId}/monitoring/check`, {
        method: 'POST',
      }),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ['monitoring', organizationId] }),
  })
}
