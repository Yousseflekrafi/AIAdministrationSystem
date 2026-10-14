import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { Connection, ConnectionTestResult, SchemaInfo, SslMode } from '@/lib/types'

export interface ConnectionInput {
  name: string
  host: string
  port: number
  database: string
  username: string
  password?: string
  ssl_mode: SslMode
}

type ConnectionWithTest = Connection & { test: ConnectionTestResult | null }

export function useConnections(projectId: string | undefined, enabled = true) {
  return useQuery({
    queryKey: ['connections', projectId],
    queryFn: ({ signal }) =>
      api<Connection[]>(`/projects/${projectId ?? ''}/connections`, { signal }),
    enabled: Boolean(projectId) && enabled,
  })
}

export function useSaveConnection(projectId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id?: string; body: Partial<ConnectionInput> }) =>
      id
        ? api<ConnectionWithTest>(`/connections/${id}`, { method: 'PATCH', body })
        : api<ConnectionWithTest>(`/projects/${projectId}/connections`, { method: 'POST', body }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['connections', projectId] }),
  })
}

export function useTestConnection(projectId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) =>
      api<ConnectionTestResult>(`/connections/${id}/test`, { method: 'POST' }),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ['connections', projectId] }),
  })
}

export function useDeleteConnection(projectId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api<undefined>(`/connections/${id}`, { method: 'DELETE' }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['connections', projectId] })
      await queryClient.invalidateQueries({ queryKey: ['resources', projectId] })
    },
  })
}

export function useSchema(connectionId: string | undefined, schema?: string) {
  return useQuery({
    queryKey: ['schema', connectionId, schema],
    queryFn: ({ signal }) =>
      api<SchemaInfo>(`/connections/${connectionId ?? ''}/schema`, { query: { schema }, signal }),
    enabled: Boolean(connectionId),
    staleTime: 60_000,
  })
}
