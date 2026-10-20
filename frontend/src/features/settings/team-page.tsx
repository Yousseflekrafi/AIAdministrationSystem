import { zodResolver } from '@hookform/resolvers/zod'
import { ShieldCheck, UserPlus } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { z } from 'zod'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Checkbox } from '@/components/ui/checkbox'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { ErrorMessage } from '@/components/ui/error-message'
import { FormField } from '@/components/ui/form-field'
import { Input, NativeSelect } from '@/components/ui/input'
import { Avatar, Badge, PageHeader, Skeleton } from '@/components/ui/misc'
import { emailSchema } from '@/features/auth/schemas'
import {
  useActiveOrganization,
  useAddMember,
  useMembers,
  useRemoveMember,
  useUpdateMember,
  useUpdateOrgSecurity,
} from '@/features/organizations/api'
import { formatDate } from '@/lib/format'
import { ORG_ROLES, type OrgRole } from '@/lib/types'
import { initials } from '@/lib/utils'
import { useAuthStore } from '@/stores/auth-store'

function AddMemberDialog({
  organizationId,
  open,
  onOpenChange,
}: {
  organizationId: string
  open: boolean
  onOpenChange: (o: boolean) => void
}) {
  const { t } = useTranslation()
  const add = useAddMember(organizationId)
  const schema = z.object({ email: emailSchema(t), role: z.enum(ORG_ROLES) })
  const form = useForm<z.infer<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: { email: '', role: 'viewer' },
  })
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!next) add.reset()
        onOpenChange(next)
      }}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t('orgs.addMember')}</DialogTitle>
          <DialogDescription>{t('orgs.addMemberDescription')}</DialogDescription>
        </DialogHeader>
        <form
          className="grid gap-4"
          noValidate
          onSubmit={form.handleSubmit((values) =>
            add.mutate(values, {
              onSuccess: () => {
                toast.success(t('orgs.memberAdded'))
                form.reset()
                onOpenChange(false)
              },
            }),
          )}
        >
          <ErrorMessage error={add.error} />
          <FormField label={t('auth.email')} error={form.formState.errors.email?.message}>
            <Input type="email" autoFocus {...form.register('email')} />
          </FormField>
          <FormField label={t('orgs.role')}>
            <NativeSelect {...form.register('role')}>
              {ORG_ROLES.map((role) => (
                <option key={role} value={role}>
                  {t(`roles.${role}`)}
                </option>
              ))}
            </NativeSelect>
          </FormField>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" loading={add.isPending}>
              {t('orgs.addMember')}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

/** Owners and admins can require two-factor authentication for every member. */
function SecurityCard({ organizationId, required }: { organizationId: string; required: boolean }) {
  const { t } = useTranslation()
  const security = useUpdateOrgSecurity(organizationId)
  const hasTwoFactor = useAuthStore((s) => s.user?.two_factor_enabled ?? false)
  return (
    <Card className="mt-6">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <ShieldCheck className="size-4" aria-hidden /> {t('twoFactor.orgTitle')}
        </CardTitle>
        <CardDescription>{t('twoFactor.orgHint')}</CardDescription>
      </CardHeader>
      <CardContent className="grid gap-2">
        <ErrorMessage error={security.error} />
        <label className="flex items-start gap-2 text-sm">
          <Checkbox
            checked={required}
            disabled={security.isPending || (!required && !hasTwoFactor)}
            onChange={(e) =>
              security.mutate(
                { require_two_factor: e.target.checked },
                { onSuccess: () => toast.success(t('twoFactor.orgSaved')) },
              )
            }
          />
          <span>{t('twoFactor.orgRequire')}</span>
        </label>
        {!hasTwoFactor && !required && (
          <p className="text-muted-foreground text-xs">{t('twoFactor.orgOwnFirst')}</p>
        )}
      </CardContent>
    </Card>
  )
}

export function TeamPage() {
  const { t } = useTranslation()
  const currentUser = useAuthStore((s) => s.user)
  const { organization } = useActiveOrganization()
  const orgId = organization?.id ?? ''
  const { data: members, isLoading, error } = useMembers(organization?.id)
  const update = useUpdateMember(orgId)
  const remove = useRemoveMember(orgId)
  const [adding, setAdding] = useState(false)
  const canManage = organization?.permissions.includes('members.manage') ?? false
  const canSecure = organization?.permissions.includes('org.update') ?? false

  return (
    <>
      <PageHeader
        title={t('orgs.members')}
        description={t('orgs.membersDescription')}
        actions={
          canManage && (
            <Button onClick={() => setAdding(true)}>
              <UserPlus /> {t('orgs.addMember')}
            </Button>
          )
        }
      />
      <ErrorMessage error={error ?? update.error ?? remove.error} className="mb-4" />
      <Card className="overflow-hidden">
        {isLoading ? (
          <div className="space-y-3 p-5">
            <Skeleton className="h-10" />
            <Skeleton className="h-10" />
          </div>
        ) : (
          <ul className="divide-y">
            {members?.map((member) => {
              const isSelf = member.user_id === currentUser?.id
              return (
                <li key={member.id} className="flex flex-wrap items-center gap-3 px-5 py-3">
                  <Avatar label={initials(member.full_name)} />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium">
                      {member.full_name}{' '}
                      {isSelf && (
                        <span className="text-muted-foreground font-normal">({t('orgs.you')})</span>
                      )}
                    </p>
                    <p className="text-muted-foreground truncate text-xs">
                      {member.email} · {t('orgs.joined')} {formatDate(member.created_at)}
                    </p>
                  </div>
                  {canManage && !isSelf ? (
                    <NativeSelect
                      aria-label={t('orgs.role')}
                      className="w-36"
                      value={member.role}
                      disabled={update.isPending}
                      onChange={(e) =>
                        update.mutate(
                          { id: member.id, role: e.target.value as OrgRole },
                          { onSuccess: () => toast.success(t('orgs.roleUpdated')) },
                        )
                      }
                    >
                      {ORG_ROLES.map((role) => (
                        <option key={role} value={role}>
                          {t(`roles.${role}`)}
                        </option>
                      ))}
                    </NativeSelect>
                  ) : (
                    <Badge tone={member.role === 'owner' ? 'primary' : 'neutral'}>
                      {t(`roles.${member.role}`)}
                    </Badge>
                  )}
                  {(canManage || isSelf) && (
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() =>
                        remove.mutate(member.id, {
                          onSuccess: () => toast.success(t('orgs.memberRemoved')),
                        })
                      }
                    >
                      {isSelf ? t('orgs.leave') : t('common.remove')}
                    </Button>
                  )}
                </li>
              )
            })}
          </ul>
        )}
      </Card>
      {organization && canSecure && (
        <SecurityCard organizationId={organization.id} required={organization.require_two_factor} />
      )}
      {organization && (
        <AddMemberDialog organizationId={organization.id} open={adding} onOpenChange={setAdding} />
      )}
    </>
  )
}
