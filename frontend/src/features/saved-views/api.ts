import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { QueryFilter } from '@/lib/types'

export interface ViewState {
  filters: QueryFilter[]
  sort: { field: string; direction: 'asc' | 'desc' } | null
  search: string
  hidden_columns: string[]
}

export interface SavedView {
  id: string
  resource_id: string
  name: string
  state: ViewState
  shared: boolean
  pinned: boolean
  mine: boolean
  created_by_name: string | null
  updated_at: string
}

export interface PinnedView {
  id: string
  resource_id: string
  resource_label: string
  name: string
  count: number | null
  unavailable: string | null
}

export function useSavedViews(resourceId: string, enabled = true) {
  return useQuery({
    queryKey: ['views', resourceId],
    queryFn: ({ signal }) => api<SavedView[]>(`/resources/${resourceId}/views`, { signal }),
    enabled,
  })
}

export function usePinnedViews(organizationId: string | undefined) {
  return useQuery({
    queryKey: ['views', 'pinned', organizationId],
    queryFn: ({ signal }) =>
      api<PinnedView[]>(`/organizations/${organizationId ?? ''}/views/pinned`, { signal }),
    enabled: Boolean(organizationId),
  })
}

export function useViewMutations(resourceId: string) {
  const queryClient = useQueryClient()
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['views'] })
  return {
    create: useMutation({
      mutationFn: (body: { name: string; state: ViewState; shared: boolean; pinned: boolean }) =>
        api<SavedView>(`/resources/${resourceId}/views`, { method: 'POST', body }),
      onSuccess: refresh,
    }),
    update: useMutation({
      mutationFn: ({ id, ...body }: { id: string } & Partial<Omit<SavedView, 'id'>>) =>
        api<SavedView>(`/resources/${resourceId}/views/${id}`, { method: 'PATCH', body }),
      onSuccess: refresh,
    }),
    remove: useMutation({
      mutationFn: (id: string) => api(`/resources/${resourceId}/views/${id}`, { method: 'DELETE' }),
      onSuccess: refresh,
    }),
  }
}
