import { ShieldCheck } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'
import { EmptyState } from '@/components/ui/misc'

/** The company requires 2FA and this account has none yet (the server refuses access too). */
export function TwoFactorRequired({ organizationName }: { organizationName: string }) {
  const { t } = useTranslation()
  return (
    <div className="flex min-h-[60vh] items-center justify-center">
      <EmptyState
        icon={<ShieldCheck />}
        title={t('twoFactor.requiredTitle')}
        description={t('twoFactor.requiredHint', { name: organizationName })}
        action={
          <Button asChild>
            <Link to="/app/settings/account">{t('twoFactor.requiredAction')}</Link>
          </Button>
        }
      />
    </div>
  )
}
