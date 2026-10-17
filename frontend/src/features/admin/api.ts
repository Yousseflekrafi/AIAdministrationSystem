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

// --- Drill-down: who signed up / signed in on a day --------------------------------

export interface DayUser {
  id: string
  email: string
  full_name: string
  platform_role: PlatformRole | null
  deleted_at: string | null
  created_at: string
  at: string
  sign_ins: number
  organizations: { id: string; name: string; role: string }[]
}

export function useUsersByDay(kind: 'signup' | 'signin', day: string | null) {
  return useQuery({
    queryKey: ['admin', 'users-by-day', kind, day],
    queryFn: ({ signal }) =>
      api<DayUser[]>('/admin/users/by-day', { query: { kind, day }, signal }),
    enabled: Boolean(day),
  })
}

// --- Contact inbox (super admin) ----------------------------------------------------

export type ContactStatus = 'new' | 'replied' | 'archived'

export interface ContactMessage {
  id: string
  created_at: string
  name: string
  email: string
  company: string
  topic: string
  message: string
  status: ContactStatus
  read_at: string | null
  replied_at: string | null
  reply_count: number
}

export interface ContactMessageDetail extends ContactMessage {
  replies: {
    id: string
    created_at: string
    body: string
    author_name: string | null
    delivered: boolean
  }[]
}

export interface InboxStats {
  days: number
  received: { date: string; count: number }[]
  by_topic: { name: string; count: number }[]
  by_status: { name: string; count: number }[]
  unread: number
  open: number
  avg_first_reply_hours: number | null
}

export function useInboxStats(enabled = true) {
  return useQuery({
    queryKey: ['admin', 'inbox', 'stats'],
    queryFn: ({ signal }) => api<InboxStats>('/admin/contact-messages/stats', { signal }),
    enabled,
    refetchInterval: 60_000,
  })
}

export function useInboxMessages(filters: { status?: string; topic?: string; search?: string }) {
  return useQuery({
    queryKey: ['admin', 'inbox', 'list', filters],
    queryFn: ({ signal }) =>
      api<{ items: ContactMessage[]; total: number }>('/admin/contact-messages', {
        query: { ...filters, page_size: 100 },
        signal,
      }),
    placeholderData: keepPreviousData,
    refetchInterval: 30_000,
  })
}

export function useInboxMessage(id: string | null) {
  const queryClient = useQueryClient()
  return useQuery({
    queryKey: ['admin', 'inbox', 'message', id],
    queryFn: async ({ signal }) => {
      const message = await api<ContactMessageDetail>(`/admin/contact-messages/${id ?? ''}`, {
        signal,
      })
      // Opening marks it read: refresh the counters and the list dots.
      void queryClient.invalidateQueries({ queryKey: ['admin', 'inbox', 'stats'] })
      void queryClient.invalidateQueries({ queryKey: ['admin', 'inbox', 'list'] })
      return message
    },
    enabled: Boolean(id),
  })
}

export function useInboxAction(id: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (action: { reply: string } | { status: 'new' | 'archived' }) =>
      'reply' in action
        ? api<ContactMessageDetail>(`/admin/contact-messages/${id}/reply`, {
            method: 'POST',
            body: { body: action.reply },
          })
        : api<ContactMessageDetail>(`/admin/contact-messages/${id}`, {
            method: 'PATCH',
            body: { status: action.status },
          }),
    onSuccess: (message) => {
      queryClient.setQueryData(['admin', 'inbox', 'message', id], message)
      void queryClient.invalidateQueries({ queryKey: ['admin', 'inbox'] })
    },
  })
}
