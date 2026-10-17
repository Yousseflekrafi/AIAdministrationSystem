import type { TFunction } from 'i18next'
import { useTranslation } from 'react-i18next'

import type { ActivityItem } from '@/features/data/overview-api'
import { useAuthStore } from '@/stores/auth-store'

export function useActorLabel() {
  const { t } = useTranslation()
  const me = useAuthStore((s) => s.user?.id)
  return (item: Pick<ActivityItem, 'actor_kind' | 'actor_name' | 'actor_user_id'>) => {
    if (item.actor_kind === 'system') return t('activity.system')
    if (item.actor_kind === 'embed') return t('activity.embedded', { name: item.actor_name ?? '?' })
    if (item.actor_user_id && item.actor_user_id === me) return t('activity.you')
    return item.actor_name ?? t('activity.someone')
  }
}

/** "Order #9912 updated" — resource label + record id + verb, translated. */
export function describeActivity(item: ActivityItem, t: TFunction): string {
  const target = item.record_id
    ? t('activity.recordRef', { resource: item.resource_label ?? '', id: item.record_id })
    : (item.resource_label ?? '')
  const key = `activity.actions.${item.action.replaceAll('.', '_')}`
  const text = t(key, { target, count: item.affected_count ?? 0 })
  return text === key ? `${item.action}${target ? ` · ${target}` : ''}` : text
}

/** Short name of an event kind ("Files uploaded"), for counts and chips. */
export function activityKind(action: string, t: TFunction): string {
  const key = `activity.kinds.${action.replaceAll('.', '_')}`
  const text = t(key)
  return text === key ? action : text
}
