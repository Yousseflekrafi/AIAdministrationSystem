import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { useActiveOrganization } from '@/features/organizations/api'
import { api } from '@/lib/api'

export interface ChangeRequest {
  id: string
  resource_id: string
  resource_label: string
  operation: 'POST' | 'PUT' | 'DELETE'
  record_ids: string[]
  values: Record<string, unknown>
  before: Record<string, unknown> | null
  field_labels: Record<string, string>
  status: 'pending' | 'approved' | 'rejected' | 'cancelled'
  requested_by_name: string | null
  mine: boolean
  decided_by_name: string | null
  decided_at: string | null
  note: string | null
  result_record_id: string | null
  created_at: string
}

/** What a write answers when the table requires approval (202). */
export interface Submitted {
  change_request: { id: string; status: string }
}

export const isSubmitted = (value: unknown): value is Submitted =>
  typeof value === 'object' && value !== null && 'change_request' in value

export function useApprovalSummary() {
  const { organization } = useActiveOrganization()
  return useQuery({
    queryKey: ['change-requests', organization?.id, 'summary'],
    queryFn: ({ signal }) =>
      api<{ waiting_for_me: number; my_pending: number }>(
        `/organizations/${organization?.id ?? ''}/change-requests/summary`,
        { signal },
      ),
    enabled: Boolean(organization?.id),
    refetchInterval: 30_000,
  })
}

export function useChangeRequests(status: 'pending' | 'decided') {
  const { organization } = useActiveOrganization()
  return useQuery({
    queryKey: ['change-requests', organization?.id, status],
    queryFn: ({ signal }) =>
      api<ChangeRequest[]>(`/organizations/${organization?.id ?? ''}/change-requests`, {
        query: { status },
        signal,
      }),
    enabled: Boolean(organization?.id),
  })
}

export function useDecide() {
  const { organization } = useActiveOrganization()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({
      id,
      action,
      note,
    }: {
      id: string
      action: 'approve' | 'reject' | 'cancel'
      note?: string
    }) =>
      api<ChangeRequest>(
        `/organizations/${organization?.id ?? ''}/change-requests/${id}/${action}`,
        { method: 'POST', body: action === 'cancel' ? undefined : { note: note || null } },
      ),
    onSuccess: (change) => {
      void queryClient.invalidateQueries({ queryKey: ['change-requests'] })
      void queryClient.invalidateQueries({ queryKey: ['records', change.resource_id] })
    },
  })
}
