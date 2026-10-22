import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import type { Submitted } from '@/features/approvals/api'
import { api } from '@/lib/api'
import type { CellValue, QueryFilter, RecordItem, RecordPage } from '@/lib/types'

export interface RecordQueryState {
  page: number
  pageSize: number
  sort: { field: string; direction: 'asc' | 'desc' } | null
  search: string
  filters: QueryFilter[]
}

export function useRecords(resourceId: string, state: RecordQueryState) {
  return useQuery({
    queryKey: ['records', resourceId, state],
    queryFn: ({ signal }) =>
      api<RecordPage>(`/resources/${resourceId}/records`, {
        query: {
          page: state.page,
          page_size: state.pageSize,
          sort: state.sort
            ? `${state.sort.direction === 'desc' ? '-' : ''}${state.sort.field}`
            : undefined,
          search: state.search || undefined,
          filters: state.filters.length ? JSON.stringify(state.filters) : undefined,
        },
        signal,
      }),
    placeholderData: keepPreviousData,
  })
}

function useInvalidateRecords(resourceId: string) {
  const queryClient = useQueryClient()
  return () => queryClient.invalidateQueries({ queryKey: ['records', resourceId] })
}

export function useSaveRecord(resourceId: string) {
  const invalidate = useInvalidateRecords(resourceId)
  return useMutation({
    mutationFn: ({ id, values }: { id?: string | null; values: Record<string, CellValue> }) =>
      id
        ? api<RecordItem | Submitted>(
            `/resources/${resourceId}/records/${encodeURIComponent(id)}`,
            {
              method: 'PUT',
              body: { values },
            },
          )
        : api<RecordItem | Submitted>(`/resources/${resourceId}/records`, {
            method: 'POST',
            body: { values },
          }),
    onSuccess: invalidate,
  })
}

export function useDeleteRecord(resourceId: string) {
  const invalidate = useInvalidateRecords(resourceId)
  return useMutation({
    mutationFn: (id: string) =>
      api<Submitted | undefined>(`/resources/${resourceId}/records/${encodeURIComponent(id)}`, {
        method: 'DELETE',
      }),
    onSuccess: invalidate,
  })
}

export interface BulkDeleteResult {
  matched: number
  deleted: number
  executed: boolean
}

export function useBulkDelete(resourceId: string) {
  const invalidate = useInvalidateRecords(resourceId)
  return useMutation({
    mutationFn: (body: { ids: string[]; confirm?: string }) =>
      api<BulkDeleteResult | Submitted>(`/resources/${resourceId}/records/bulk-delete`, {
        method: 'POST',
        body,
      }),
    onSuccess: (result) => {
      if ('executed' in result && result.executed) void invalidate()
    },
  })
}
