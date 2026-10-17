import type { TFunction } from 'i18next'
import {
  BellRing,
  Building2,
  Database,
  FolderKanban,
  Megaphone,
  RefreshCw,
  Table2,
} from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { toast } from 'sonner'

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
import { Badge, Skeleton } from '@/components/ui/misc'
import { ConnectionStatusBadge } from '@/components/ui/status-badge'
import { formatDateTime } from '@/lib/format'

import { type AlertDraft, MessageOwnerButton, RaiseAlertDialog } from './alert-dialog'
import { type ConnectionHealthRow, useAdminAction, useAdminCan, useConnectionHealth } from './api'

function draftFor(c: ConnectionHealthRow, t: TFunction): AlertDraft {
  // The failure template only makes sense for a failing connection.
  if (c.status === 'healthy' || c.status === 'untested') {
    return {
      organizationId: c.organization_id,
      organizationName: c.organization_name,
      connectionId: c.id,
    }
  }
  return {
    organizationId: c.organization_id,
    organizationName: c.organization_name,
    connectionId: c.id,
    severity: 'critical',
    title: t('admin.alerts.connectionTitle', { name: c.name }),
    message: t('admin.alerts.connectionMessage', {
      name: c.name,
      project: c.project_name,
      target: `${c.host}:${c.port}/${c.database}`,
      error: c.last_error ?? t(`connectionStatus.${c.status}`),
    }),
  }
}

/**
 * Which customer connections are healthy or failing: company, project, database and the
 * tables it serves (no credentials). Staff can re-check, message the owner or alert the company.
 */
export function ConnectionsDialog({
  status,
  open,
  onClose,
}: {
  status: string | null
  open: boolean
  onClose: () => void
}) {
  const { t } = useTranslation()
  const { data, isLoading, error } = useConnectionHealth(status, open)
  const action = useAdminAction()
  const canAlert = useAdminCan('platform.alerts.manage')
  const canMessage = useAdminCan('platform.organizations.manage')
  const [draft, setDraft] = useState<AlertDraft | null>(null)
  return (
    <>
      <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
        <DialogContent className="max-h-[85vh] max-w-3xl overflow-y-auto">
          <DialogHeader>
            <DialogTitle>
              {status
                ? t('admin.connectionsDialog.titleStatus', {
                    status: t(`connectionStatus.${status}`),
                  })
                : t('admin.connectionsDialog.title')}
            </DialogTitle>
            <DialogDescription>{t('admin.connectionsDialog.hint')}</DialogDescription>
          </DialogHeader>
          <ErrorMessage error={error ?? action.error} />
          {isLoading ? (
            <Skeleton className="h-32" />
          ) : !data?.length ? (
            <p className="text-muted-foreground py-6 text-center text-sm">
              {t('admin.connectionsDialog.none')}
            </p>
          ) : (
            <ul className="divide-y rounded-lg border">
              {data.map((c) => (
                <li key={c.id} className="space-y-2 p-3 text-sm">
                  <div className="flex flex-wrap items-center gap-2">
                    <Database className="text-muted-foreground size-4" aria-hidden />
                    <span className="font-medium">{c.name}</span>
                    <ConnectionStatusBadge status={c.status} />
                    {c.open_alert && (
                      <Badge tone="warning" className="gap-1">
                        <BellRing className="size-3" aria-hidden /> {t('admin.alerts.alerted')}
                      </Badge>
                    )}
                    <span className="text-muted-foreground ms-auto text-xs">
                      {c.last_checked_at
                        ? t('connections.lastChecked', { date: formatDateTime(c.last_checked_at) })
                        : t('connections.neverChecked')}
                    </span>
                  </div>
                  <p className="text-muted-foreground flex flex-wrap items-center gap-x-4 gap-y-1 text-xs">
                    <span className="flex items-center gap-1">
                      <Building2 className="size-3.5" aria-hidden />
                      <Link
                        to={`/admin/organizations/${c.organization_id}`}
                        className="text-foreground hover:underline"
                      >
                        {c.organization_name}
                      </Link>
                    </span>
                    <span className="flex items-center gap-1">
                      <FolderKanban className="size-3.5" aria-hidden /> {c.project_name}
                    </span>
                    <span className="font-mono">
                      {c.engine} · {c.host}:{c.port}/{c.database}
                    </span>
                  </p>
                  <p className="text-muted-foreground flex items-start gap-1 text-xs">
                    <Table2 className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                    {c.tables.length
                      ? t('admin.connectionsDialog.tables', {
                          count: c.tables.length,
                          names: c.tables.join(', '),
                        })
                      : t('admin.connectionsDialog.noTables')}
                  </p>
                  {c.last_error && (
                    <p className="bg-destructive/10 text-destructive rounded-md px-3 py-2 text-xs">
                      {c.last_error}
                    </p>
                  )}
                  <div className="flex flex-wrap items-center gap-2">
                    {c.owner_email && (
                      <span className="text-muted-foreground flex items-center gap-1 text-xs">
                        {t('admin.connectionsDialog.owner', {
                          name: c.owner_name ?? '',
                          email: c.owner_email,
                        })}
                        <CopyButton value={c.owner_email} label={t('admin.dayUsers.copyEmail')} />
                      </span>
                    )}
                    <div className="ms-auto flex flex-wrap gap-2">
                      <Button
                        size="sm"
                        variant="outline"
                        loading={
                          action.isPending && action.variables === `/connections/${c.id}/check`
                        }
                        onClick={() =>
                          action.mutate(`/connections/${c.id}/check`, {
                            onSuccess: () => toast.success(t('admin.checked')),
                          })
                        }
                      >
                        <RefreshCw /> {t('admin.checkNow')}
                      </Button>
                      {canMessage && (
                        <MessageOwnerButton
                          ownerId={c.owner_id}
                          organizationId={c.organization_id}
                        />
                      )}
                      {canAlert && (
                        <Button
                          size="sm"
                          variant={c.status === 'healthy' ? 'outline' : 'default'}
                          onClick={() => setDraft(draftFor(c, t))}
                        >
                          <Megaphone /> {t('admin.alerts.alertCompany')}
                        </Button>
                      )}
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </DialogContent>
      </Dialog>
      <RaiseAlertDialog draft={draft} onClose={() => setDraft(null)} />
    </>
  )
}
