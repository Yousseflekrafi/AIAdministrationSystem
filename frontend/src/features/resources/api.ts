import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api'
import type {
  FieldConfig,
  Operation,
  ResourceConfig,
  ResourceSettings,
  ResourceSummary,
  ResourceView,
} from '@/lib/types'

export interface ResourceInput {
  connection_id: string
  schema_name: string
  table_name: string
  label?: string
  allowed_operations: Operation[]
  enabled: boolean
  fields: FieldConfig[]
  settings: ResourceSettings
}

export function useResources(projectId: string | undefined) {
  return useQuery({
    queryKey: ['resources', projectId],
    queryFn: ({ signal }) =>
      api<ResourceSummary[]>(`/projects/${projectId ?? ''}/resources`, { signal }),
    enabled: Boolean(projectId),
  })
}

export function useResourceView(resourceId: string | undefined) {
  return useQuery({
    queryKey: ['resource', resourceId],
    queryFn: ({ signal }) => api<ResourceView>(`/resources/${resourceId ?? ''}`, { signal }),
    enabled: Boolean(resourceId),
  })
}

export function useResourceConfig(resourceId: string | undefined) {
  return useQuery({
    queryKey: ['resource-config', resourceId],
    queryFn: ({ signal }) =>
      api<ResourceConfig>(`/resources/${resourceId ?? ''}/config`, { signal }),
    enabled: Boolean(resourceId),
  })
}

export function useSaveResource(projectId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id?: string; body: Partial<ResourceInput> }) =>
      id
        ? api<ResourceConfig>(`/resources/${id}`, {
            method: 'PATCH',
            body: {
              label: body.label,
              allowed_operations: body.allowed_operations,
              enabled: body.enabled,
              fields: body.fields,
              settings: body.settings,
            },
          })
        : api<ResourceConfig>(`/projects/${projectId}/resources`, { method: 'POST', body }),
    onSuccess: async (resource) => {
      await queryClient.invalidateQueries({ queryKey: ['resources', projectId] })
      await queryClient.invalidateQueries({ queryKey: ['resource', resource.id] })
      await queryClient.invalidateQueries({ queryKey: ['resource-config', resource.id] })
      await queryClient.invalidateQueries({ queryKey: ['records', resource.id] })
    },
  })
}

export function useDeleteResource(projectId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api<undefined>(`/resources/${id}`, { method: 'DELETE' }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['resources', projectId] }),
  })
}
