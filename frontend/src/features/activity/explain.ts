import type { TFunction } from 'i18next'

interface Explainable {
  action: string
  status: string
  reason?: string | null
  details?: Record<string, unknown> | null
}

/** Which explanation applies: action + reason/cause as recorded in the audit log. */
function explanationCode(e: Explainable): string | null {
  const reason = e.reason ?? ''
  const cause = typeof e.details?.cause === 'string' ? e.details.cause : null
  if (e.action === 'ai.ask') {
    if (reason === 'model_unavailable') return `ai_${cause ?? 'model_unavailable'}`
    if (reason === 'invalid_output') return 'ai_invalid_output'
  }
  if (e.action.startsWith('connection.') || e.action.startsWith('platform.connection')) {
    if (['auth_failed', 'unreachable', 'error'].includes(reason)) return `conn_${reason}`
  }
  if (e.action === 'auth.login' && reason) return `login_${reason}`
  if (reason) return reason.toLowerCase()
  if (e.status === 'denied') return 'denied'
  if (e.status === 'failure') return 'failure'
  return null
}

/** "What happened" and "what to do" in plain words, or null for routine events. */
export function explainEvent(
  t: TFunction,
  e: Explainable,
): { what: string; fix: string | null } | null {
  if (e.status === 'success') return null
  const code = explanationCode(e)
  const generic = e.status === 'denied' ? 'denied' : 'failure'
  for (const key of [code, generic]) {
    if (!key) continue
    const what = t(`explain.${key}.what`, { defaultValue: '' })
    if (what) {
      const fix = t(`explain.${key}.fix`, { defaultValue: '' })
      return { what, fix: fix || null }
    }
  }
  return null
}
