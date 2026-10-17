import { useTranslation } from 'react-i18next'

import { PageHeader } from '@/components/ui/misc'
import { ActivityFeed } from '@/features/activity/activity-feed'

import { ResourceBrowser } from './resource-browser'

export function DataIndexPage() {
  const { t } = useTranslation()
  return (
    <>
      <PageHeader title={t('data.title')} description={t('data.description')} />
      <ResourceBrowser mode="data" />
      <ActivityFeed className="mt-8" title={t('activity.recentChanges')} limit={10} />
    </>
  )
}
