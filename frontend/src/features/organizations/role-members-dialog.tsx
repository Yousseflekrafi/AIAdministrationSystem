import { useTranslation } from 'react-i18next'

import { CopyButton } from '@/components/ui/copy-button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { ErrorMessage } from '@/components/ui/error-message'
import { Avatar, Skeleton } from '@/components/ui/misc'
import { formatDate } from '@/lib/format'
import { initials } from '@/lib/utils'

import { useActiveOrganization, useMembers } from './api'

/** Who holds a role in the company (drill-down from "Team by role"). */
export function RoleMembersDialog({ role, onClose }: { role: string | null; onClose: () => void }) {
  const { t } = useTranslation()
  const { organization } = useActiveOrganization()
  const { data, isLoading, error } = useMembers(role ? organization?.id : undefined)
  const people = (data ?? []).filter((m) => m.role === role)
  return (
    <Dialog open={role !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>{role ? t(`roles.${role}`) : ''}</DialogTitle>
          <DialogDescription>
            {role ? t(`drill.roleHint.${role}`, { defaultValue: '' }) : ''}
          </DialogDescription>
        </DialogHeader>
        <ErrorMessage error={error} />
        {isLoading ? (
          <Skeleton className="h-24" />
        ) : (
          <ul className="divide-y rounded-lg border">
            {people.map((m) => (
              <li key={m.id} className="flex items-center gap-3 p-3 text-sm">
                <Avatar label={initials(m.full_name)} />
                <div className="min-w-0 flex-1">
                  <p className="font-medium">{m.full_name}</p>
                  <p className="text-muted-foreground flex items-center gap-1 text-xs">
                    <span className="truncate">{m.email}</span>
                    <CopyButton value={m.email} label={t('admin.dayUsers.copyEmail')} />
                  </p>
                </div>
                <span className="text-muted-foreground text-xs">
                  {t('drill.memberSince', { date: formatDate(m.created_at) })}
                </span>
              </li>
            ))}
          </ul>
        )}
      </DialogContent>
    </Dialog>
  )
}
