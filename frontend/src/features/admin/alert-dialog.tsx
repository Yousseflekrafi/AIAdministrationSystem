import { Megaphone, MessageSquare } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { ErrorMessage } from '@/components/ui/error-message'
import { Input, NativeSelect, Textarea } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { useStartConversation } from '@/features/messages/api'

import { type AlertAudience, type AlertSeverity, useAlertRecipients, useRaiseAlert } from './api'

export interface AlertDraft {
  organizationId: string
  organizationName: string
  connectionId?: string | null
  title?: string
  message?: string
  severity?: AlertSeverity
}

/** Opens a support conversation with a company owner in the admin messenger. */
export function MessageOwnerButton({
  ownerId,
  organizationId,
  size = 'sm',
}: {
  ownerId: string | null
  organizationId: string
  size?: 'sm' | 'default'
}) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const start = useStartConversation()
  if (!ownerId) return null
  return (
    <Button
      size={size}
      variant="outline"
      loading={start.isPending}
      onClick={() =>
        start.mutate(
          { user_id: ownerId, organization_id: organizationId },
          {
            onSuccess: (c) => void navigate(`/admin/messages?conversation=${c.id}`),
            onError: () => toast.error(t('admin.alerts.messageFailed')),
          },
        )
      }
    >
      {!start.isPending && <MessageSquare />} {t('admin.alerts.messageOwner')}
    </Button>
  )
}

function AlertForm({ draft, onDone }: { draft: AlertDraft; onDone: () => void }) {
  const { t } = useTranslation()
  const raise = useRaiseAlert(draft.organizationId)
  const [title, setTitle] = useState(draft.title ?? '')
  const [message, setMessage] = useState(draft.message ?? '')
  const [severity, setSeverity] = useState<AlertSeverity>(draft.severity ?? 'warning')
  const [audience, setAudience] = useState<AlertAudience>('technical')
  const [sendEmail, setSendEmail] = useState(true)
  const people = useAlertRecipients(draft.organizationId, audience)
  const valid = title.trim().length >= 3 && message.trim().length >= 3
  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault()
        if (!valid) return
        raise.mutate(
          {
            title: title.trim(),
            message: message.trim(),
            severity,
            audience,
            connection_id: draft.connectionId ?? null,
            send_email: sendEmail,
          },
          {
            onSuccess: (a) => {
              toast.success(t('admin.alerts.sent', { count: a.emailed }))
              onDone()
            },
          },
        )
      }}
    >
      <ErrorMessage error={raise.error} />
      <div className="space-y-1.5">
        <Label htmlFor="alert-title">{t('admin.alerts.titleLabel')}</Label>
        <Input
          id="alert-title"
          value={title}
          maxLength={200}
          onChange={(e) => setTitle(e.target.value)}
        />
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="alert-message">{t('admin.alerts.messageLabel')}</Label>
        <Textarea
          id="alert-message"
          rows={5}
          value={message}
          maxLength={4000}
          onChange={(e) => setMessage(e.target.value)}
        />
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor="alert-severity">{t('admin.alerts.severity')}</Label>
          <NativeSelect
            id="alert-severity"
            value={severity}
            onChange={(e) => setSeverity(e.target.value as AlertSeverity)}
          >
            {(['info', 'warning', 'critical'] as const).map((s) => (
              <option key={s} value={s}>
                {t(`admin.alerts.severities.${s}`)}
              </option>
            ))}
          </NativeSelect>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="alert-audience">{t('admin.alerts.audience')}</Label>
          <NativeSelect
            id="alert-audience"
            value={audience}
            onChange={(e) => setAudience(e.target.value as AlertAudience)}
          >
            {(['technical', 'owners', 'all'] as const).map((a) => (
              <option key={a} value={a}>
                {t(`admin.alerts.audiences.${a}`)}
              </option>
            ))}
          </NativeSelect>
        </div>
      </div>
      <p className="text-muted-foreground text-xs">
        {people.data
          ? t('admin.alerts.recipients', {
              count: people.data.length,
              names: people.data
                .slice(0, 4)
                .map((p) => p.full_name)
                .join(', '),
            })
          : '…'}
      </p>
      <label className="flex items-center gap-2 text-sm">
        <Checkbox checked={sendEmail} onChange={(e) => setSendEmail(e.target.checked)} />
        {t('admin.alerts.sendEmail')}
      </label>
      <div className="flex justify-end gap-2">
        <Button type="button" variant="outline" onClick={onDone}>
          {t('common.cancel')}
        </Button>
        <Button type="submit" loading={raise.isPending} disabled={!valid}>
          {!raise.isPending && <Megaphone />} {t('admin.alerts.send')}
        </Button>
      </div>
    </form>
  )
}

/** Super admin: alert a company's members (email + in-app banner). */
export function RaiseAlertDialog({
  draft,
  onClose,
}: {
  draft: AlertDraft | null
  onClose: () => void
}) {
  const { t } = useTranslation()
  return (
    <Dialog open={draft !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>
            {t('admin.alerts.dialogTitle', { name: draft?.organizationName ?? '' })}
          </DialogTitle>
          <DialogDescription>{t('admin.alerts.dialogHint')}</DialogDescription>
        </DialogHeader>
        {draft && <AlertForm key={draft.organizationId} draft={draft} onDone={onClose} />}
      </DialogContent>
    </Dialog>
  )
}
