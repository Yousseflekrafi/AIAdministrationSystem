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

import { useForgotPassword } from './api'
import { emailSchema } from './schemas'

export function ForgotPasswordPage() {
  const { t } = useTranslation()
  const forgot = useForgotPassword()
  const schema = z.object({ email: emailSchema(t) })
  const form = useForm<z.infer<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: { email: '' },
  })
  const footer = (
    <Link to="/auth/login" className="text-foreground font-medium hover:underline">
      {t('auth.backToSignIn')}
    </Link>
  )

  return (
    <AuthLayout title={t('auth.forgotTitle')} subtitle={t('auth.forgotSubtitle')} footer={footer}>
      {forgot.isSuccess ? (
        <div className="flex flex-col items-center gap-3 text-center">
          <MailCheck className="text-primary size-8" aria-hidden />
          <p className="text-sm">{forgot.data.message}</p>
        </div>
      ) : (
        <form
          onSubmit={form.handleSubmit((values) => forgot.mutate(values))}
          className="grid gap-4"
          noValidate
        >
          <ErrorMessage error={forgot.error} />
          <FormField label={t('auth.email')} error={form.formState.errors.email?.message}>
            <Input type="email" autoComplete="email" autoFocus {...form.register('email')} />
          </FormField>
          <Button type="submit" loading={forgot.isPending} className="w-full">
            {t('auth.sendResetLink')}
          </Button>
        </form>
      )}
    </AuthLayout>
  )
}
