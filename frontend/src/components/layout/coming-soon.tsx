import { Construction } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { EmptyState, PageHeader } from '@/components/ui/misc'

/** Honest placeholder for sections scheduled in later phases of the roadmap. */
export function ComingSoon({ titleKey, phase }: { titleKey: string; phase: string }) {
  const { t } = useTranslation()
  return (
    <>
      <PageHeader title={t(titleKey)} />
      <EmptyState
        icon={<Construction />}
        title={t('common.comingSoon')}
        description={t('common.plannedFor', { phase })}
      />
    </>
  )
}
