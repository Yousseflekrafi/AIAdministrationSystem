import { CheckCircle2, Loader2, XCircle } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'

import { AuthLayout } from '@/components/layout/auth-layout'
import { Button } from '@/components/ui/button'
import { useAuthStore } from '@/stores/auth-store'

import { useVerifyEmail } from './api'

export function VerifyEmailPage() {
  const { t } = useTranslation()
  const [params] = useSearchParams()
  const token = params.get('token') ?? ''
  const verify = useVerifyEmail()
  const authenticated = useAuthStore((s) => s.status === 'authenticated')
  const started = useRef(false)

  useEffect(() => {
    // Tokens are single-use: guard against React StrictMode's double effect run.
    if (token && !started.current) {
      started.current = true
      verify.mutate({ token })
    }
  }, [token, verify])

  const failed = !token || verify.isError
  return (
    <AuthLayout title={t('auth.verifyTitle')}>
      <div className="flex flex-col items-center gap-3 text-center">
        {failed ? (
          <>
            <XCircle className="text-destructive size-8" aria-hidden />
            <p className="text-sm">{t('auth.invalidLink')}</p>
          </>
        ) : verify.isSuccess ? (
          <>
            <CheckCircle2 className="text-success size-8" aria-hidden />
            <p className="text-sm">{verify.data.message}</p>
          </>
        ) : (
          <>
            <Loader2 className="text-muted-foreground size-8 animate-spin" aria-hidden />
            <p className="text-sm">{t('auth.verifying')}</p>
          </>
        )}
        {(failed || verify.isSuccess) && (
          <Button asChild className="mt-2 w-full">
            <Link to={authenticated ? '/app' : '/auth/login'}>
              {authenticated ? t('common.goHome') : t('auth.signIn')}
            </Link>
          </Button>
        )}
      </div>
    </AuthLayout>
  )
}
