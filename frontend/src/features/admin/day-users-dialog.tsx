import { ArrowRight, Building2 } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import { Button } from '@/components/ui/button'
import { CopyButton } from '@/components/ui/copy-button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { ErrorMessage } from '@/components/ui/error-message'
import { Avatar, Badge, Skeleton } from '@/components/ui/misc'
import { formatDate, formatDateTime } from '@/lib/format'
import { initials } from '@/lib/utils'

import { useUsersByDay } from './api'

/** Who signed up / signed in on one day, opened from the overview charts. */
export function DayUsersDialog({
  kind,
  day,
  onClose,
}: {
  kind: 'signup' | 'signin'
  day: string | null
  onClose: () => void
}) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { data, isLoading, error } = useUsersByDay(kind, day)
  return (
    <Dialog open={day !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[85vh] max-w-2xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>
            {t(kind === 'signup' ? 'admin.dayUsers.signupsTitle' : 'admin.dayUsers.signinsTitle', {
              date: day ? formatDate(day, { dateStyle: 'full', timeZone: 'UTC' }) : '',
            })}
          </DialogTitle>
          <DialogDescription>
            {t('admin.dayUsers.count', { count: data?.length ?? 0 })}
          </DialogDescription>
        </DialogHeader>
        <ErrorMessage error={error} />
        {isLoading ? (
          <div className="space-y-2">
            {Array.from({ length: 3 }, (_, i) => (
              <Skeleton key={i} className="h-16" />
            ))}
          </div>
        ) : data?.length === 0 ? (
          <p className="text-muted-foreground py-6 text-center text-sm">
            {t('admin.dayUsers.none')}
          </p>
        ) : (
          <ul className="divide-y rounded-lg border">
            {data?.map((u) => (
              <li key={u.id} className="flex flex-wrap items-center gap-3 p-3">
                <Avatar label={initials(u.full_name)} />
                <div className="min-w-0 flex-1 space-y-1">
                  <p className="flex flex-wrap items-center gap-2 font-medium">
                    {u.full_name}
                    {u.platform_role && (
                      <Badge tone="primary">{t(`admin.roles.${u.platform_role}`)}</Badge>
                    )}
                    {u.deleted_at && <Badge tone="destructive">{t('history.deleted')}</Badge>}
                  </p>
                  <p className="text-muted-foreground flex items-center gap-1 text-sm">
                    <span className="truncate">{u.email}</span>
                    <CopyButton value={u.email} label={t('admin.dayUsers.copyEmail')} />
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {u.organizations.length === 0 ? (
                      <span className="text-muted-foreground text-xs">
                        {t('admin.dayUsers.noOrganization')}
                      </span>
                    ) : (
                      u.organizations.map((o) => (
                        <Badge key={o.id} className="gap-1 font-normal">
                          <Building2 className="size-3" aria-hidden /> {o.name} ·{' '}
                          {t(`roles.${o.role}`)}
                        </Badge>
                      ))
                    )}
                  </div>
                  <p className="text-muted-foreground text-xs">
                    {kind === 'signup'
                      ? t('admin.dayUsers.signedUpAt', { time: formatDateTime(u.at) })
                      : t('admin.dayUsers.lastSignIn', {
                          time: formatDateTime(u.at),
                          count: u.sign_ins,
                        })}
                  </p>
                </div>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    onClose()
                    void navigate(`/admin/users/${u.id}`)
                  }}
                >
                  {t('admin.dayUsers.open')} <ArrowRight className="rtl:rotate-180" />
                </Button>
              </li>
            ))}
          </ul>
        )}
      </DialogContent>
    </Dialog>
  )
}
