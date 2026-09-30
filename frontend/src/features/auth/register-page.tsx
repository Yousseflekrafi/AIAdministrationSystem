import { zodResolver } from '@hookform/resolvers/zod'
import { MailCheck } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { z } from 'zod'

import { AuthLayout } from '@/components/layout/auth-layout'
import { Button } from '@/components/ui/button'
import { ErrorMessage } from '@/components/ui/error-message'
import { FormField } from '@/components/ui/form-field'
import { Input } from '@/components/ui/input'

import { useRegister } from './api'
import { emailSchema, passwordSchema } from './schemas'

export function RegisterPage() {
  const { t } = useTranslation()
  const register = useRegister()
  const schema = z.object({
    full_name: z.string().trim().min(1, t('auth.required')).max(200),
    email: emailSchema(t),
    password: passwordSchema(t),
  })
  const form = useForm<z.infer<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: { full_name: '', email: '', password: '' },
  })
  const footer = (
    <>
      {t('auth.haveAccount')}{' '}
      <Link to="/auth/login" className="text-foreground font-medium hover:underline">
        {t('auth.signIn')}
      </Link>
    </>
  )

  if (register.isSuccess) {
    return (
      <AuthLayout title={t('auth.checkEmail')} footer={footer}>
        <div className="flex flex-col items-center gap-3 text-center">
          <MailCheck className="text-primary size-8" aria-hidden />
          <p className="text-sm">{t('auth.registered', { email: register.data.email })}</p>
          <Button asChild className="mt-2 w-full">
            <Link to="/auth/login">{t('auth.signIn')}</Link>
          </Button>
        </div>
      </AuthLayout>
    )
  }

  return (
    <AuthLayout
      title={t('auth.registerTitle')}
      subtitle={t('auth.registerSubtitle')}
      footer={footer}
    >
      <form
        onSubmit={form.handleSubmit((values) => register.mutate(values))}
        className="grid gap-4"
        noValidate
      >
        <ErrorMessage error={register.error} />
        <FormField label={t('auth.fullName')} error={form.formState.errors.full_name?.message}>
          <Input autoComplete="name" autoFocus {...form.register('full_name')} />
        </FormField>
        <FormField label={t('auth.email')} error={form.formState.errors.email?.message}>
          <Input type="email" autoComplete="email" {...form.register('email')} />
        </FormField>
        <FormField
          label={t('auth.password')}
          hint={t('auth.passwordHint')}
          error={form.formState.errors.password?.message}
        >
          <Input type="password" autoComplete="new-password" {...form.register('password')} />
        </FormField>
        <Button type="submit" loading={register.isPending} className="w-full">
          {t('auth.signUp')}
        </Button>
      </form>
    </AuthLayout>
  )
}
