import { keepPreviousData, useQuery } from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { QueryFilter } from '@/lib/types'

export interface NamedCount {
  name: string
  count: number
}
export interface DailyActivity {
  date: string
  succeeded: number
  problems: number
}
export interface DailyOperations {
  date: string
  create: number
  update: number
  delete: number
}
export interface DailyCount {
  date: string
  count: number
}

export interface OrganizationAnalytics {
  days: number
  members_by_role: NamedCount[]
  resources_by_project: NamedCount[]
  activity: DailyActivity[] | null
  operations: DailyOperations[] | null
  top_actions: NamedCount[] | null
}

export interface PlatformAnalytics {
  days: number
  signups: DailyCount[]
  sign_ins: DailyCount[]
  activity: DailyActivity[]
  connections_by_status: NamedCount[]
  top_organizations: NamedCount[]
}

export type AggregateMetric = 'count' | 'sum' | 'avg' | 'min' | 'max'

export interface AggregateResult {
  field: string
  kind: 'category' | 'time'
  bucket: string | null
  metric?: AggregateMetric
  value_field?: string | null
  buckets: { key: string | number | boolean | null; count: number; value?: number | null }[]
  total: number
}

export function useOrganizationAnalytics(organizationId: string | undefined) {
  return useQuery({
    queryKey: ['analytics', organizationId],
    queryFn: ({ signal }) =>
      api<OrganizationAnalytics>(`/organizations/${organizationId ?? ''}/analytics`, { signal }),
    enabled: Boolean(organizationId),
    staleTime: 60_000,
  })
}

export function usePlatformAnalytics() {
  return useQuery({
    queryKey: ['admin', 'analytics'],
    queryFn: ({ signal }) => api<PlatformAnalytics>('/admin/analytics', { signal }),
    staleTime: 60_000,
  })
}

export function useAggregate(
  resourceId: string,
  params: {
    field: string | null
    bucket: string
    search: string
    filters: QueryFilter[]
    metric?: AggregateMetric
    valueField?: string | null
  },
) {
  return useQuery({
    queryKey: ['records', resourceId, 'aggregate', params],
    queryFn: ({ signal }) =>
      api<AggregateResult>(`/resources/${resourceId}/records/aggregate`, {
        query: {
          group_by: params.field,
          bucket: params.bucket,
          metric: params.metric && params.metric !== 'count' ? params.metric : undefined,
          value_field: params.metric && params.metric !== 'count' ? params.valueField : undefined,
          search: params.search || undefined,
          filters: params.filters.length ? JSON.stringify(params.filters) : undefined,
        },
        signal,
      }),
    enabled:
      Boolean(params.field) &&
      (!params.metric || params.metric === 'count' || Boolean(params.valueField)),
    placeholderData: keepPreviousData,
  })
}
