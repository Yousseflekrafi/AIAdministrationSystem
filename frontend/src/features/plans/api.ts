import { useQuery } from '@tanstack/react-query'

import { api } from '@/lib/api'

export const PLAN_LIMIT_KEYS = [
  'members',
  'projects',
  'connections',
  'resources',
  'ai_questions_per_month',
  'embed_keys',
] as const
export type LimitKey = (typeof PLAN_LIMIT_KEYS)[number]

export interface PlanInfo {
  plan: 'starter' | 'team' | 'enterprise'
  enforced: boolean
  limits: Record<LimitKey, number | null>
  usage: Record<LimitKey, number>
}

export function usePlan(organizationId: string | undefined) {
  return useQuery({
    queryKey: ['organizations', organizationId, 'plan'],
    queryFn: ({ signal }) =>
      api<PlanInfo>(`/organizations/${organizationId ?? ''}/plan`, { signal }),
    enabled: Boolean(organizationId),
  })
}
