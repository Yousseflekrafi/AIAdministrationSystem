import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, apiDownload, saveBlob } from '@/lib/api'
import { isEmbedPage } from '@/lib/embed-mode'
import type { Operation, QueryFilter, RecordItem, RecordPage } from '@/lib/types'

export type AccessLevel = 'full' | 'read_write' | 'read_only'
export type ActorKind = 'user' | 'embed' | 'system'

export interface ResourceOverview {
  id: string
  project_id: string
  project_name: string
  slug: string
  label: string
  operations: Operation[]
  access_level: AccessLevel
  can_export: boolean
  record_count: number | null
  trend: {
    field: string
    points: { date: string; count: number }[]
    this_week: number
    last_week: number
    change_pct: number | null
  } | null
  status: { field: string; items: { value: string; count: number }[] } | null
  last_activity: {
    action: string
    at: string
    actor_user_id: string | null
    actor_name: string | null
    actor_kind: ActorKind
  } | null
  error: string | null
}

export interface ActivityItem {
  id: string
  at: string
  action: string
  status: 'success' | 'failure' | 'denied'
  resource_id: string | null
  resource_label: string | null
  record_id: string | null
  affected_count: number | null
  actor_user_id: string | null
  actor_name: string | null
  actor_kind: ActorKind
  resource_type?: string | null
  target_label?: string | null
  reason?: string | null
  details?: Record<string, string | number | boolean> | null
  ip_address?: string | null
  request_id?: string | null
}

export interface ActivityFilters {
  scope: 'data' | 'all'
  day?: string
  outcome?: 'success' | 'problem'
  action?: string
  resource_id?: string
}

/** Drill-down: the events behind a chart point (role-scoped by the server). */
export function useActivityEvents(
  organizationId: string | undefined,
  filters: ActivityFilters | null,
) {
  return useQuery({
    queryKey: ['activity-events', organizationId, filters],
    queryFn: ({ signal }) =>
      api<ActivityItem[]>(`/organizations/${organizationId ?? ''}/activity`, {
        query: { ...filters, limit: 200 },
        signal,
      }),
    enabled: Boolean(organizationId && filters),
  })
}

export function useDataOverview(organizationId: string | undefined) {
  return useQuery({
    queryKey: ['data-overview', organizationId],
    queryFn: ({ signal }) =>
      api<ResourceOverview[]>(`/organizations/${organizationId ?? ''}/data/overview`, { signal }),
    enabled: Boolean(organizationId),
    staleTime: 30_000,
    refetchInterval: 60_000,
  })
}

export function useActivity(
  organizationId: string | undefined,
  params: { scope?: 'data' | 'all'; resourceId?: string; limit?: number } = {},
) {
  return useQuery({
    queryKey: ['activity', organizationId, params],
    queryFn: ({ signal }) =>
      api<ActivityItem[]>(`/organizations/${organizationId ?? ''}/activity`, {
        query: { scope: params.scope, resource_id: params.resourceId, limit: params.limit },
        signal,
      }),
    enabled: Boolean(organizationId),
    refetchInterval: 30_000,
  })
}

export interface ExportParams {
  format: 'csv' | 'xlsx'
  search?: string
  filters?: QueryFilter[]
  sort?: { field: string; direction: 'asc' | 'desc' }[]
}

export function useExportRecords(resourceId: string) {
  return useMutation({
    mutationFn: async (params: ExportParams) => {
      const { blob, filename } = await apiDownload(
        `/resources/${resourceId}/records/export`,
        params,
      )
      saveBlob(blob, filename)
    },
  })
}

// --- Ask AI -------------------------------------------------------------------------

export interface AIIntent {
  intent: 'query' | 'mutation' | 'unsupported'
  resource: string | null
  operation: Operation | null
  fields: string[]
  filters: QueryFilter[]
  sort: { field: string; direction: 'asc' | 'desc' }[]
  limit: number
  values: Record<string, string | number | boolean | null>
  group_by: string | null
  bucket: 'day' | 'week' | 'month' | null
  metric: 'count' | 'sum' | 'avg' | 'min' | 'max'
  value_field: string | null
  reason: string | null
}

export interface AIAggregate {
  field: string
  kind: 'category' | 'time'
  bucket: string | null
  metric: 'count' | 'sum' | 'avg' | 'min' | 'max'
  value_field: string | null
  buckets: { key: string | number | boolean | null; count: number; value: number | null }[]
  total: number
}

export interface AIAnswer {
  kind: 'records' | 'aggregate' | 'proposal' | 'unsupported' | 'refused' | 'care'
  message: string | null
  intent: AIIntent | null
  records: RecordPage | null
  fields: string[]
  aggregate: AIAggregate | null
  proposal: {
    operation: Operation
    values: Record<string, string | number | boolean | null>
    matches: RecordItem[]
    total_matches: number
  } | null
  model: string | null
  /** Answered from a saved answer to the same question: no AI call, no cost. */
  from_cache?: boolean
  interaction_id: string | null
  conversation_id: string | null
}

export interface AIHistoryItem {
  id: string
  created_at: string
  conversation_id: string
  question: string
  result_kind: string
  result_summary: string | null
  intent: AIIntent | null
}

export function useAskAI(resourceId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({
      question,
      conversationId,
      fresh = false,
    }: {
      question: string
      conversationId: string | null
      /** Ask the model again even if a saved answer exists. */
      fresh?: boolean
    }) =>
      api<AIAnswer>(`/resources/${resourceId}/ai/ask`, {
        method: 'POST',
        body: {
          question,
          ...(conversationId ? { conversation_id: conversationId } : {}),
          ...(fresh ? { fresh: true } : {}),
        },
      }),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ['ai-history', resourceId] }),
  })
}

/** The caller's own earlier questions about this resource. */
export function useAIHistory(resourceId: string) {
  return useQuery({
    queryKey: ['ai-history', resourceId],
    queryFn: ({ signal }) =>
      api<AIHistoryItem[]>(`/resources/${resourceId}/ai/history`, { query: { limit: 20 }, signal }),
  })
}

export function useAIStatus() {
  return useQuery({
    queryKey: ['ai-status'],
    queryFn: ({ signal }) =>
      api<{ provider: string; model: string; available: boolean }>('/ai/status', { signal }),
    staleTime: 60_000,
    // Members only; an embedded panel just tries and shows any error inline.
    enabled: !isEmbedPage(),
  })
}
