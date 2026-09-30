import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import { useAuthStore } from '@/stores/auth-store'

import { useResendVerification } from './api'

export function EmailVerificationBanner() {
  const { t } = useTranslation()
  const user = useAuthStore((s) => s.user)
  const resend = useResendVerification()
  if (!user || user.email_verified) return null
  return (
    <div className="bg-warning/15 flex flex-wrap items-center justify-center gap-x-3 gap-y-1 border-b px-4 py-2 text-sm">
      <span>{t('auth.verifyBanner')}</span>
      {resend.isSuccess ? (
        <span className="text-muted-foreground">{t('auth.verificationSent')}</span>
      ) : (
        <Button
          variant="link"
          size="sm"
          className="h-auto p-0"
          loading={resend.isPending}
          onClick={() => resend.mutate({ email: user.email })}
        >
          {t('auth.resendVerification')}
        </Button>
      )}
    </div>
  )
}
