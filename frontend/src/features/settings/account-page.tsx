import { zodResolver } from '@hookform/resolvers/zod'
import { Monitor } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { z } from 'zod'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { ErrorMessage } from '@/components/ui/error-message'
import { FormField } from '@/components/ui/form-field'
import { Input } from '@/components/ui/input'
import { Badge, PageHeader, Skeleton } from '@/components/ui/misc'
import { useChangePassword, useRevokeSession, useSessions } from '@/features/auth/api'
import { passwordSchema } from '@/features/auth/schemas'
import { useActiveOrganization } from '@/features/organizations/api'
import { ReviewCard } from '@/features/reviews/review-card'
import { formatDateTime } from '@/lib/format'
import { useAuthStore } from '@/stores/auth-store'

import { TwoFactorCard } from './two-factor-card'

function ChangePasswordCard() {
  const { t } = useTranslation()
  const change = useChangePassword()
  const schema = z.object({
    current_password: z.string().min(1, t('auth.required')),
    new_password: passwordSchema(t),
  })
  const form = useForm<z.infer<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: { current_password: '', new_password: '' },
  })
  return (
    <Card>
      <CardHeader>
        <CardTitle>{t('account.changePassword')}</CardTitle>
      </CardHeader>
      <CardContent>
        <form
          className="grid max-w-sm gap-4"
          noValidate
          onSubmit={form.handleSubmit((values) =>
            change.mutate(values, {
              onSuccess: () => {
                toast.success(t('account.passwordChanged'))
                form.reset()
              },
            }),
          )}
        >
          <ErrorMessage error={change.error} />
          <FormField
            label={t('auth.currentPassword')}
            error={form.formState.errors.current_password?.message}
          >
            <Input
              type="password"
              autoComplete="current-password"
              {...form.register('current_password')}
            />
          </FormField>
          <FormField
            label={t('auth.newPassword')}
            hint={t('auth.passwordHint')}
            error={form.formState.errors.new_password?.message}
          >
            <Input type="password" autoComplete="new-password" {...form.register('new_password')} />
          </FormField>
          <Button type="submit" loading={change.isPending} className="justify-self-start">
            {t('common.save')}
          </Button>
        </form>
      </CardContent>
    </Card>
  )
}

function SessionsCard() {
  const { t } = useTranslation()
  const { data: sessions, isLoading, error } = useSessions()
  const revoke = useRevokeSession()
  return (
    <Card>
      <CardHeader>
        <CardTitle>{t('account.sessions')}</CardTitle>
        <CardDescription>{t('account.sessionsDescription')}</CardDescription>
      </CardHeader>
      <CardContent>
        <ErrorMessage error={error ?? revoke.error} />
        {isLoading ? (
          <Skeleton className="h-12" />
        ) : (
          <ul className="divide-y">
            {sessions?.map((session) => (
              <li key={session.id} className="flex items-center gap-3 py-3 first:pt-0 last:pb-0">
                <Monitor className="text-muted-foreground size-4 shrink-0" aria-hidden />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm">
                    {session.user_agent ?? t('account.unknownDevice')}
                  </p>
                  <p className="text-muted-foreground text-xs">
                    {session.ip_address ?? '—'} ·{' '}
                    {t('account.lastActive', {
                      date: formatDateTime(session.last_used_at ?? session.created_at),
                    })}
                  </p>
                </div>
                {session.current ? (
                  <Badge tone="success">{t('account.current')}</Badge>
                ) : (
                  <Button variant="outline" size="sm" onClick={() => revoke.mutate(session.id)}>
                    {t('account.revoke')}
                  </Button>
                )}
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  )
}

export function AccountPage() {
  const { t } = useTranslation()
  const user = useAuthStore((s) => s.user)
  const { organization } = useActiveOrganization()
  // Blocked by the company's 2FA rule: only the account itself is usable here.
  const blocked = Boolean(organization?.require_two_factor && !user?.two_factor_enabled)
  return (
    <>
      <PageHeader title={t('account.title')} />
      <div className="grid gap-6">
        <Card>
          <CardHeader>
            <CardTitle>{t('account.profile')}</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-1 text-sm">
            <p className="font-medium">{user?.full_name}</p>
            <p className="text-muted-foreground">{user?.email}</p>
          </CardContent>
        </Card>
        <TwoFactorCard />
        {!blocked && <ReviewCard />}
        <ChangePasswordCard />
        <SessionsCard />
      </div>
    </>
  )
}
