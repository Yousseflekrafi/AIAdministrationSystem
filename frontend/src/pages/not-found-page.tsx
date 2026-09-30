import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'

export function NotFoundPage() {
  const { t } = useTranslation()
  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center gap-3 text-center">
      <p className="text-muted-foreground font-mono text-sm">404</p>
      <h1 className="text-2xl font-semibold tracking-tight">{t('common.notFound')}</h1>
      <p className="text-muted-foreground max-w-sm text-sm">{t('common.notFoundDescription')}</p>
      <Button asChild className="mt-2">
        <Link to="/app">{t('common.goHome')}</Link>
      </Button>
    </div>
  )
}
