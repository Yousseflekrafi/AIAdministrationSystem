export type OrgRole = 'owner' | 'admin' | 'developer' | 'analyst' | 'viewer'

export const ORG_ROLES: OrgRole[] = ['owner', 'admin', 'developer', 'analyst', 'viewer']

export interface User {
  id: string
  email: string
  full_name: string
  email_verified: boolean
  locale: string
  platform_role: PlatformRole | null
  created_at: string
  two_factor_enabled: boolean
}

/** Password accepted; an authenticator or recovery code finishes signing in. */
export interface TwoFactorRequired {
  two_factor_required: true
  challenge: string
}

export interface TokenResponse {
  access_token: string
  token_type: 'bearer'
  expires_at: string
  user: User
  idle_timeout_seconds: number
}

export interface Organization {
  id: string
  name: string
  slug: string
  status: OrganizationStatus
  role: OrgRole
  permissions: string[]
  created_at: string
  require_two_factor: boolean
}

export interface Member {
  id: string
  user_id: string
  email: string
  full_name: string
  role: OrgRole
  created_at: string
}

export interface Project {
  id: string
  organization_id: string
  name: string
  slug: string
  description: string | null
  created_at: string
  updated_at: string
}

export interface AuthSessionInfo {
  id: string
  created_at: string
  last_used_at: string | null
  expires_at: string
  ip_address: string | null
  user_agent: string | null
  current: boolean
}

export interface AuditLogEntry {
  id: string
  created_at: string
  organization_id: string | null
  project_id: string | null
  actor_type: 'user' | 'api_key' | 'system' | 'anonymous'
  actor_user_id: string | null
  action: string
  status: 'success' | 'failure' | 'denied'
  resource_type: string | null
  resource_id: string | null
  operation: string | null
  affected_count: number | null
  ip_address: string | null
  request_id: string | null
  details: Record<string, unknown>
}

export interface Page<T> {
  items: T[]
  total: number
  limit: number
  offset: number
}

// --- Platform (back office) ---------------------------------------------------------

export type PlatformRole = 'super_admin' | 'platform_developer'
export type OrganizationStatus = 'active' | 'suspended'

// --- Connections & schema -----------------------------------------------------------

export type ConnectionStatus = 'untested' | 'healthy' | 'unreachable' | 'auth_failed' | 'error'
export type SslMode = 'disable' | 'prefer' | 'require' | 'verify-ca' | 'verify-full'
export const DATABASE_ENGINES = ['postgresql', 'mysql'] as const
export type DatabaseEngine = (typeof DATABASE_ENGINES)[number]

export const SSL_MODES: SslMode[] = ['disable', 'prefer', 'require', 'verify-ca', 'verify-full']

export interface Connection {
  id: string
  project_id: string
  name: string
  engine: DatabaseEngine
  host: string
  port: number
  database: string
  username: string
  ssl_mode: SslMode
  status: ConnectionStatus
  last_checked_at: string | null
  last_error: string | null
  created_at: string
  updated_at: string
}

export interface ConnectionTestResult {
  status: ConnectionStatus
  message: string
  latency_ms: number | null
  server_version: string | null
  warnings: string[]
}

export type TypeCategory =
  | 'integer'
  | 'decimal'
  | 'float'
  | 'boolean'
  | 'date'
  | 'datetime'
  | 'time'
  | 'uuid'
  | 'text'
  | 'json'
  | 'other'

export interface ColumnInfo {
  name: string
  data_type: string
  category: TypeCategory
  nullable: boolean
  has_default: boolean
  is_identity: boolean
  is_generated: boolean
  position: number
}

export interface TableInfo {
  schema_name: string
  name: string
  kind: string
  estimated_rows: number | null
  privileges: { select: boolean; insert: boolean; update: boolean; delete: boolean }
  columns: ColumnInfo[]
  primary_key: string[]
  foreign_keys: {
    name: string
    columns: string[]
    ref_schema: string
    ref_table: string
    ref_columns: string[]
  }[]
}

export interface SchemaInfo {
  schemas: string[]
  tables: TableInfo[]
}

// --- Resources ---------------------------------------------------------------------

export type Operation = 'GET' | 'POST' | 'PUT' | 'DELETE'
export const OPERATIONS: Operation[] = ['GET', 'POST', 'PUT', 'DELETE']
export type FilterOperator =
  | 'eq'
  | 'neq'
  | 'gt'
  | 'gte'
  | 'lt'
  | 'lte'
  | 'contains'
  | 'starts_with'
  | 'in'
  | 'is_null'
  | 'not_null'

export interface ResourceSettings {
  default_sort: { field: string; direction: 'asc' | 'desc' } | null
  page_size: number
  require_approval?: boolean
}

export interface FieldConfig {
  column_name: string
  label?: string | null
  visibility: 'visible' | 'hidden'
  access: 'read_only' | 'editable'
  sensitive: boolean
  filterable: boolean
  sortable: boolean
  searchable: boolean
}

export interface ResourceConfig {
  id: string
  project_id: string
  connection_id: string
  slug: string
  label: string
  schema_name: string
  table_name: string
  primary_key: string[]
  allowed_operations: Operation[]
  enabled: boolean
  settings: ResourceSettings
  fields: (FieldConfig & { label: string; data_type: string; category: TypeCategory })[]
}

export interface ResourceSummary {
  id: string
  project_id: string
  slug: string
  label: string
  enabled: boolean
  operations: Operation[]
}

export interface FieldView {
  name: string
  label: string
  data_type: string
  category: TypeCategory
  nullable: boolean
  editable: boolean
  masked: boolean
  filterable: boolean
  sortable: boolean
  searchable: boolean
  operators: FilterOperator[]
}

export interface ResourceView extends ResourceSummary {
  primary_key: string | null
  fields: FieldView[]
  settings: ResourceSettings
}

export type CellValue = string | number | boolean | null | Record<string, unknown> | unknown[]

export interface RecordItem {
  id: string | null
  values: Record<string, CellValue>
}

export interface RecordPage {
  items: RecordItem[]
  total: number
  page: number
  page_size: number
}

export interface QueryFilter {
  field: string
  operator: FilterOperator
  value?: string | number | boolean | null | (string | number | boolean | null)[]
}

// --- Monitoring --------------------------------------------------------------------

export interface ConnectionHealth {
  id: string
  name: string
  project_id: string
  project_name: string
  engine: string
  status: ConnectionStatus
  last_checked_at: string | null
  last_error: string | null
}

export interface Monitoring {
  summary: {
    connections_total: number
    connections_unhealthy: number
    failures_24h: number
    denials_24h: number
    failed_logins_24h: number
  }
  connections: ConnectionHealth[]
  recent_events: AuditLogEntry[]
  timeline: { date: string; failures: number; denials: number; failed_logins: number }[]
  top_problems: { name: string; count: number }[]
}
