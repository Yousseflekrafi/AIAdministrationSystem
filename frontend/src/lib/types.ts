export type OrgRole = 'owner' | 'admin' | 'developer' | 'analyst' | 'viewer'

export const ORG_ROLES: OrgRole[] = ['owner', 'admin', 'developer', 'analyst', 'viewer']

export interface User {
  id: string
  email: string
  full_name: string
  email_verified: boolean
  locale: string
  created_at: string
}

export interface TokenResponse {
  access_token: string
  token_type: 'bearer'
  expires_at: string
  user: User
}

export interface Organization {
  id: string
  name: string
  slug: string
  role: OrgRole
  permissions: string[]
  created_at: string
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
