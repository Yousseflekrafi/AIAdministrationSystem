import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { Clock } from 'lucide-react'
import { Link, useLocation, useNavigate } from 'react-router'
import { z } from 'zod'

import { AuthLayout } from '@/components/layout/auth-layout'
import { Button } from '@/components/ui/button'
import { ErrorMessage } from '@/components/ui/error-message'
import { FormField } from '@/components/ui/form-field'
import { Input } from '@/components/ui/input'
import { useAuthStore } from '@/stores/auth-store'

import { useLogin } from './api'
import { emailSchema } from './schemas'

export function LoginPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const location = useLocation()
  const login = useLogin()
  const signedOutIdle = useAuthStore((s) => s.signOutReason === 'idle')
  const schema = z.object({
    email: emailSchema(t),
    password: z.string().min(1, t('auth.required')),
  })
  const form = useForm<z.infer<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: { email: '', password: '' },
  })
  const from = (location.state as { from?: string } | null)?.from ?? '/app'

  const onSubmit = form.handleSubmit((values) =>
    login.mutate(values, { onSuccess: () => void navigate(from, { replace: true }) }),
  )

  return (
    <AuthLayout
      title={t('auth.welcomeBack')}
      subtitle={t('auth.loginSubtitle')}
      footer={
        <>
          {t('auth.noAccount')}{' '}
          <Link to="/auth/register" className="text-foreground font-medium hover:underline">
            {t('auth.signUp')}
          </Link>
        </>
      }
    >
      <form onSubmit={onSubmit} className="grid gap-4" noValidate>
        {signedOutIdle && !login.error && (
          <p
            role="status"
            className="bg-warning/15 flex items-start gap-2 rounded-lg px-3 py-2.5 text-sm"
          >
            <Clock className="mt-0.5 size-4 shrink-0" aria-hidden /> {t('idle.signedOut')}
          </p>
        )}
        <ErrorMessage error={login.error} />
        <FormField label={t('auth.email')} error={form.formState.errors.email?.message}>
          <Input type="email" autoComplete="email" autoFocus {...form.register('email')} />
        </FormField>
        <div className="grid gap-2">
          <FormField label={t('auth.password')} error={form.formState.errors.password?.message}>
            <Input type="password" autoComplete="current-password" {...form.register('password')} />
          </FormField>
          <Link
            to="/auth/forgot-password"
            className="text-muted-foreground hover:text-foreground justify-self-end text-xs"
          >
            {t('auth.forgotPassword')}
          </Link>
        </div>
        <Button type="submit" loading={login.isPending} className="w-full">
          {login.isPending ? t('auth.signingIn') : t('auth.signIn')}
        </Button>
      </form>
    </AuthLayout>
  )
}
