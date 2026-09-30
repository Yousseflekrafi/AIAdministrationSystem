import { zodResolver } from '@hookform/resolvers/zod'
import { CheckCircle2 } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'
import { z } from 'zod'

import { AuthLayout } from '@/components/layout/auth-layout'
import { Button } from '@/components/ui/button'
import { ErrorMessage } from '@/components/ui/error-message'
import { FormField } from '@/components/ui/form-field'
import { Input } from '@/components/ui/input'

import { useResetPassword } from './api'
import { passwordSchema } from './schemas'

export function ResetPasswordPage() {
  const { t } = useTranslation()
  const [params] = useSearchParams()
  const token = params.get('token') ?? ''
  const reset = useResetPassword()
  const schema = z
    .object({ password: passwordSchema(t), confirm: z.string() })
    .refine((v) => v.password === v.confirm, {
      message: t('auth.passwordsDontMatch'),
      path: ['confirm'],
    })
  const form = useForm<z.infer<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: { password: '', confirm: '' },
  })
  const footer = (
    <Link to="/auth/login" className="text-foreground font-medium hover:underline">
      {t('auth.backToSignIn')}
    </Link>
  )

  if (!token) {
    return (
      <AuthLayout title={t('auth.resetTitle')} footer={footer}>
        <p className="text-sm">{t('auth.invalidLink')}</p>
      </AuthLayout>
    )
  }

  return (
    <AuthLayout title={t('auth.resetTitle')} footer={footer}>
      {reset.isSuccess ? (
        <div className="flex flex-col items-center gap-3 text-center">
          <CheckCircle2 className="text-success size-8" aria-hidden />
          <p className="text-sm">{reset.data.message}</p>
          <Button asChild className="mt-2 w-full">
            <Link to="/auth/login">{t('auth.signIn')}</Link>
          </Button>
        </div>
      ) : (
        <form
          onSubmit={form.handleSubmit(({ password }) => reset.mutate({ token, password }))}
          className="grid gap-4"
          noValidate
        >
          <ErrorMessage error={reset.error} />
          <FormField
            label={t('auth.newPassword')}
            hint={t('auth.passwordHint')}
            error={form.formState.errors.password?.message}
          >
            <Input
              type="password"
              autoComplete="new-password"
              autoFocus
              {...form.register('password')}
            />
          </FormField>
          <FormField
            label={t('auth.confirmPassword')}
            error={form.formState.errors.confirm?.message}
          >
            <Input type="password" autoComplete="new-password" {...form.register('confirm')} />
          </FormField>
          <Button type="submit" loading={reset.isPending} className="w-full">
            {t('auth.resetPassword')}
          </Button>
        </form>
      )}
    </AuthLayout>
  )
}
