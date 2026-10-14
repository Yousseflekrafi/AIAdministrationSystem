import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api'
import type {
  AuditLogEntry,
  ConnectionStatus,
  OrganizationStatus,
  OrgRole,
  Page,
  PlatformRole,
} from '@/lib/types'

export interface ServiceHealth {
  database: string
  redis: string
  ai: string
}

export interface AdminOverview {
  organizations: number
  organizations_suspended: number
  users: number
  users_active_30d: number
  signups_30d: number
  projects: number
  connections: number
  connections_unhealthy: number
  resources: number
  failures_24h: number
  denials_24h: number
  services: ServiceHealth
}

export interface AdminOrganization {
  id: string
  name: string
  slug: string
  status: OrganizationStatus
  owner_email: string | null
  members: number
  projects: number
  connections: number
  connections_unhealthy: number
  created_at: string
}

export interface AdminConnection {
  id: string
  name: string
  engine: string
  host: string
  port: number
  database: string
  ssl_mode: string
  status: ConnectionStatus
  last_checked_at: string | null
  last_error: string | null
}

export interface AdminOrganizationDetail {
  organization: AdminOrganization
  members: {
    user_id: string
    email: string
    full_name: string
    role: OrgRole
    joined_at: string
    last_login_at: string | null
  }[]
  projects: {
    id: string
    name: string
    slug: string
    created_at: string
    resources: number
    connections: AdminConnection[]
  }[]
  recent_activity: AuditLogEntry[]
  activity: { date: string; succeeded: number; problems: number }[]
}

export interface AdminUser {
  id: string
  email: string
  full_name: string
  email_verified: boolean
  is_active: boolean
  deleted_at: string | null
  platform_role: PlatformRole | null
  organizations: number
  last_login_at: string | null
  created_at: string
}

export interface AdminSystem {
  environment: string
  version: string
  services: ServiceHealth
  llm_provider: string
  llm_model: string
  rate_limits: Record<string, number>
  customer_statement_timeout_ms: number
  max_page_size: number
}

export function useAdminMe(enabled: boolean) {
  return useQuery({
    queryKey: ['admin', 'me'],
    queryFn: ({ signal }) =>
      api<{ platform_role: PlatformRole; permissions: string[] }>('/admin/me', { signal }),
    enabled,
  })
}

export function useAdminCan(permission: string): boolean {
  const { data } = useAdminMe(true)
  return data?.permissions.includes(permission) ?? false
}

export function useAdminOverview() {
  return useQuery({
    queryKey: ['admin', 'overview'],
    queryFn: ({ signal }) => api<AdminOverview>('/admin/overview', { signal }),
    refetchInterval: 60_000,
  })
}

export function useAdminOrganizations(search: string) {
  return useQuery({
    queryKey: ['admin', 'organizations', search],
    queryFn: ({ signal }) =>
      api<{ items: AdminOrganization[]; total: number }>('/admin/organizations', {
        query: { search: search || undefined, limit: 100 },
        signal,
      }),
    placeholderData: keepPreviousData,
  })
}

export function useAdminOrganization(id: string | undefined) {
  return useQuery({
    queryKey: ['admin', 'organization', id],
    queryFn: ({ signal }) =>
      api<AdminOrganizationDetail>(`/admin/organizations/${id ?? ''}`, { signal }),
    enabled: Boolean(id),
  })
}

export function useAdminUsers(search: string, includeDeleted = false) {
  return useQuery({
    queryKey: ['admin', 'users', search, includeDeleted],
    queryFn: ({ signal }) =>
      api<{ items: AdminUser[]; total: number }>('/admin/users', {
        query: {
          search: search || undefined,
          limit: 100,
          include_deleted: includeDeleted ? 'true' : undefined,
        },
        signal,
      }),
    placeholderData: keepPreviousData,
  })
}

export function useAdminAudit(filters: { status?: string; action?: string; offset: number }) {
  return useQuery({
    queryKey: ['admin', 'audit', filters],
    queryFn: ({ signal }) =>
      api<Page<AuditLogEntry>>('/admin/audit-logs', {
        query: {
          status: filters.status,
          action: filters.action,
          limit: 50,
          offset: filters.offset,
        },
        signal,
      }),
    placeholderData: keepPreviousData,
  })
}

export function useAdminSystem() {
  return useQuery({
    queryKey: ['admin', 'system'],
    queryFn: ({ signal }) => api<AdminSystem>('/admin/system', { signal }),
  })
}

export function useAdminAction() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (path: string) => api<unknown>(`/admin${path}`, { method: 'POST' }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['admin'] }),
  })
}
