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
  plan: 'starter' | 'team' | 'enterprise'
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

/** Super admin: move a company to another plan. */
export function useChangePlan(organizationId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (plan: string) =>
      api<unknown>(`/admin/organizations/${organizationId}/plan`, {
        method: 'PUT',
        body: { plan },
      }),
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

export function useInboxMessages(filters: {
  status?: string
  topic?: string
  search?: string
  day?: string
  archived?: boolean
}) {
  return useQuery({
    queryKey: ['admin', 'inbox', 'list', filters],
    queryFn: ({ signal }) =>
      api<{ items: ContactMessage[]; total: number }>('/admin/contact-messages', {
        query: {
          ...filters,
          archived: filters.archived === undefined ? undefined : String(filters.archived),
          page_size: 100,
        },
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

// --- AI conversations (safety review, super admin) ----------------------------------

export type AISeverity = 'none' | 'low' | 'medium' | 'high' | 'critical'
export type AIReviewStatus = 'open' | 'reviewed' | 'dismissed' | 'escalated'

export interface AIInteractionRow {
  id: string
  created_at: string
  conversation_id: string
  organization_id: string | null
  organization_name: string | null
  resource_label: string
  actor_kind: 'user' | 'embed' | 'system'
  actor_user_id: string | null
  actor_name: string | null
  actor_email: string | null
  question: string
  intent: Record<string, unknown> | null
  result_kind: string
  result_summary: string | null
  status: 'success' | 'failure' | 'denied'
  model: string | null
  latency_ms: number | null
  from_cache?: boolean
  input_tokens?: number
  output_tokens?: number
  flags: string[]
  severity: AISeverity
  review_status: AIReviewStatus | null
  reviewed_by_name: string | null
  reviewed_at: string | null
  review_note: string | null
}

export interface AIReviewStats {
  days: number
  daily: { date: string; total: number; flagged: number }[]
  by_flag: { name: string; count: number }[]
  by_severity: { name: string; count: number }[]
  total: number
  flagged: number
  open_reviews: number
  critical_open: number
}

export function useAIReviewStats(enabled = true) {
  return useQuery({
    queryKey: ['admin', 'ai', 'stats'],
    queryFn: ({ signal }) => api<AIReviewStats>('/admin/ai/stats', { signal }),
    enabled,
    refetchInterval: 60_000,
  })
}

export function useAIInteractions(filters: {
  flagged?: boolean
  day?: string
  severity?: string
  flag?: string
  review_status?: string
  result?: string
  search?: string
}) {
  return useQuery({
    queryKey: ['admin', 'ai', 'list', filters],
    queryFn: ({ signal }) =>
      api<{ items: AIInteractionRow[]; total: number }>('/admin/ai/interactions', {
        query: {
          ...filters,
          flagged: filters.flagged === undefined ? undefined : String(filters.flagged),
          page_size: 100,
        },
        signal,
      }),
    placeholderData: keepPreviousData,
    refetchInterval: 30_000,
  })
}

export function useAIInteraction(id: string | null) {
  return useQuery({
    queryKey: ['admin', 'ai', 'interaction', id],
    queryFn: ({ signal }) =>
      api<AIInteractionRow>(`/admin/ai/interactions/${id ?? ''}`, { signal }),
    enabled: Boolean(id),
  })
}

export function useAIConversation(conversationId: string | null) {
  return useQuery({
    queryKey: ['admin', 'ai', 'conversation', conversationId],
    queryFn: ({ signal }) =>
      api<AIInteractionRow[]>(`/admin/ai/conversations/${conversationId ?? ''}`, { signal }),
    enabled: Boolean(conversationId),
  })
}

export function useReviewAI() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({
      id,
      review_status,
      note,
    }: {
      id: string
      review_status: AIReviewStatus
      note?: string
    }) =>
      api<AIInteractionRow>(`/admin/ai/interactions/${id}`, {
        method: 'PATCH',
        body: { review_status, note: note || null },
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['admin', 'ai'] }),
  })
}

// --- Embeds & billing (super admin) --------------------------------------------------

export interface EmbedKeyBillingRow {
  id: string
  organization_id: string
  organization_name: string
  name: string
  key_prefix: string
  role: string
  tables: string[]
  allowed_origins: string[]
  created_at: string
  created_by_name: string | null
  created_by_email: string | null
  last_used_at: string | null
  revoked_at: string | null
  sessions_30d: number
  actions_30d: number
}

export interface EmbedUsageReport {
  month: string
  rows: {
    organization_id: string
    organization_name: string
    active_keys: number
    keys_created: number
    sessions: number
    visitors: number
    actions: number
  }[]
}

export function useEmbedKeysBilling(organizationId?: string, enabled = true) {
  return useQuery({
    queryKey: ['admin', 'embeds', organizationId ?? 'all'],
    queryFn: ({ signal }) =>
      api<EmbedKeyBillingRow[]>('/admin/embeds', {
        query: { organization_id: organizationId },
        signal,
      }),
    enabled,
  })
}

export function useEmbedUsage(month: string) {
  return useQuery({
    queryKey: ['admin', 'embeds', 'usage', month],
    queryFn: ({ signal }) =>
      api<EmbedUsageReport>('/admin/embeds/usage', { query: { month }, signal }),
    placeholderData: keepPreviousData,
  })
}

export interface AIUsageTotals {
  questions: number
  cached?: number
  failed: number
  input_tokens: number
  output_tokens: number
  cost_usd: number
}

export interface AIModelPart extends AIUsageTotals {
  model: string
  label: string
}

export interface AIUsageCompany extends AIUsageTotals {
  organization_id: string
  organization_name: string
  current_model: string | null
  follows_default: boolean
  models: AIModelPart[]
}

export interface AIUsageReport {
  month: string
  priced: boolean
  totals: AIUsageTotals
  companies_total: number
  companies_using: number
  by_model: (AIModelPart & { provider: string; companies: number })[]
  rows: AIUsageCompany[]
}

export function useAIUsage(month: string) {
  return useQuery({
    queryKey: ['admin', 'ai-usage', month],
    queryFn: ({ signal }) => api<AIUsageReport>('/admin/ai/usage', { query: { month }, signal }),
    placeholderData: keepPreviousData,
  })
}

// --- Overview drill-downs and company alerts ------------------------------------------

export interface ProblemEvent extends AuditLogEntry {
  actor_name: string | null
  actor_email: string | null
  organization_name: string | null
  project_name: string | null
  target_label: string | null
}

export interface ProblemScope {
  organizationId?: string
  userId?: string
  /** Every event of the day, not only failures and denials. */
  includeSuccess?: boolean
}

export function useProblemsByDay(day: string | null, scope: ProblemScope = {}) {
  return useQuery({
    queryKey: ['admin', 'problems', day, scope],
    queryFn: ({ signal }) =>
      api<ProblemEvent[]>('/admin/problems', {
        query: {
          day: day ?? '',
          organization_id: scope.organizationId,
          user_id: scope.userId,
          include_success: scope.includeSuccess ? 'true' : undefined,
        },
        signal,
      }),
    enabled: Boolean(day),
  })
}

export interface ConnectionHealthRow extends AdminConnection {
  organization_id: string
  organization_name: string
  project_id: string
  project_name: string
  tables: string[]
  owner_id: string | null
  owner_name: string | null
  owner_email: string | null
  open_alert: boolean
}

export function useConnectionHealth(status: string | null, enabled = true) {
  return useQuery({
    queryKey: ['admin', 'connections', status ?? 'all'],
    queryFn: ({ signal }) =>
      api<ConnectionHealthRow[]>('/admin/connections', {
        query: { status: status ?? undefined },
        signal,
      }),
    enabled,
  })
}

export type AlertSeverity = 'info' | 'warning' | 'critical'
export type AlertAudience = 'owners' | 'technical' | 'all'

export interface OrganizationAlert {
  id: string
  created_at: string
  organization_id: string
  organization_name: string | null
  project_id: string | null
  connection_id: string | null
  severity: AlertSeverity
  audience: AlertAudience
  title: string
  message: string
  automatic: boolean
  created_by_name: string | null
  emailed: number
  resolved_at: string | null
}

export function useOrgAlerts(organizationId: string | undefined, enabled = true) {
  return useQuery({
    queryKey: ['admin', 'alerts', organizationId],
    queryFn: ({ signal }) =>
      api<OrganizationAlert[]>('/admin/alerts', {
        query: { organization_id: organizationId, limit: 20 },
        signal,
      }),
    enabled: enabled && Boolean(organizationId),
  })
}

export function useAlertRecipients(organizationId: string | null, audience: AlertAudience) {
  return useQuery({
    queryKey: ['admin', 'alert-recipients', organizationId, audience],
    queryFn: ({ signal }) =>
      api<{ id: string; full_name: string; email: string }[]>(
        `/admin/organizations/${organizationId ?? ''}/alert-recipients`,
        { query: { audience }, signal },
      ),
    enabled: Boolean(organizationId),
  })
}

export function useRaiseAlert(organizationId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: {
      title: string
      message: string
      severity: AlertSeverity
      audience: AlertAudience
      connection_id?: string | null
      send_email: boolean
    }) =>
      api<OrganizationAlert>(`/admin/organizations/${organizationId}/alerts`, {
        method: 'POST',
        body,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['admin', 'alerts'] })
      void queryClient.invalidateQueries({ queryKey: ['admin', 'connections'] })
    },
  })
}

export function useResolveAlert() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) =>
      api<OrganizationAlert>(`/admin/alerts/${id}/resolve`, { method: 'POST' }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['admin', 'alerts'] })
      void queryClient.invalidateQueries({ queryKey: ['admin', 'connections'] })
    },
  })
}

// --- AI model diagnostics ------------------------------------------------------------

export interface AIModelPull {
  state: 'idle' | 'running' | 'done' | 'failed'
  status: string | null
  completed: number | null
  total: number | null
  error: string | null
}

export interface AIModelStatus {
  provider: string
  /** Hosted API (Groq, OpenAI, Anthropic): no download and no memory to manage. */
  hosted: boolean
  key_status: 'ok' | 'missing' | 'rejected' | 'unknown' | null
  base_url: string
  model: string
  timeout_seconds: number
  keep_alive: string
  num_ctx: number
  reachable: boolean
  version: string | null
  installed: { name: string; size: number | null }[]
  model_installed: boolean
  available_models?: string[]
  model_loaded: boolean
  pull: AIModelPull
}

export interface AIModelTest {
  ok: boolean
  cause: string | null
  detail: string | null
  latency_ms: number | null
  expected: boolean
  intent: Record<string, unknown> | null
  advice: string[]
}

export function useAIModelStatus() {
  return useQuery({
    queryKey: ['admin', 'ai-model'],
    queryFn: ({ signal }) => api<AIModelStatus>('/admin/ai/model', { signal }),
    // Poll faster while a download runs.
    refetchInterval: (q) => (q.state.data?.pull.state === 'running' ? 2_000 : 30_000),
  })
}

export function useTestAIModel() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => api<AIModelTest>('/admin/ai/model/test', { method: 'POST' }),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ['admin', 'ai-model'] }),
  })
}

export function usePullAIModel() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => api<AIModelPull>('/admin/ai/model/pull', { method: 'POST' }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['admin', 'ai-model'] }),
  })
}

export function useAllAlerts(active: boolean | undefined, enabled = true) {
  return useQuery({
    queryKey: ['admin', 'alerts', 'all', active],
    queryFn: ({ signal }) =>
      api<OrganizationAlert[]>('/admin/alerts', {
        query: { active: active === undefined ? undefined : String(active), limit: 200 },
        signal,
      }),
    enabled,
  })
}

export function useArchiveUsage() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (month: string) =>
      api<{ id: string; title: string }>('/admin/embeds/usage/archive', {
        method: 'POST',
        query: { month },
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['documents', '/admin/documents'] }),
  })
}
