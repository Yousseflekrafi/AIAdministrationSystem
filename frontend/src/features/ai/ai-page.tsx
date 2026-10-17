import { ShieldCheck, Sparkles } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { Badge, PageHeader } from '@/components/ui/misc'
import { ResourceBrowser } from '@/features/data/resource-browser'
import { useAIStatus } from '@/features/data/overview-api'

/** Pick a table, then ask in plain language inside it. */
export function AIPage() {
  const { t } = useTranslation()
  const status = useAIStatus()
  return (
    <>
      <PageHeader
        title={t('ai.pageTitle')}
        description={t('ai.pageDescription')}
        actions={
          status.data && (
            <Badge tone={status.data.available ? 'success' : 'warning'} className="gap-1.5">
              <Sparkles className="size-3" aria-hidden />
              {status.data.available
                ? t('ai.online', { model: status.data.model })
                : t('ai.offline')}
            </Badge>
          )
        }
      />
      <div className="bg-accent/50 mb-6 flex gap-3 rounded-xl border p-4 text-sm">
        <ShieldCheck className="text-primary mt-0.5 size-5 shrink-0" aria-hidden />
        <p className="text-muted-foreground">{t('ai.boundaries')}</p>
      </div>
      <ResourceBrowser mode="ai" />
    </>
  )
}
