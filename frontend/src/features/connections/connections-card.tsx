import { Database, Pencil, Plus, RefreshCw, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { ErrorMessage } from '@/components/ui/error-message'
import { Skeleton } from '@/components/ui/misc'
import { ConnectionStatusBadge } from '@/components/ui/status-badge'
import { formatDateTime } from '@/lib/format'
import type { Connection } from '@/lib/types'

import { useConnections, useDeleteConnection, useTestConnection } from './api'
import { ConnectionDialog } from './connection-dialog'

export function ConnectionsCard({ projectId }: { projectId: string }) {
  const { t } = useTranslation()
  const { data: connections, isLoading, error } = useConnections(projectId)
  const test = useTestConnection(projectId)
  const remove = useDeleteConnection(projectId)
  const [editing, setEditing] = useState<Connection | null>(null)
  const [dialogOpen, setDialogOpen] = useState(false)
  const [deleting, setDeleting] = useState<Connection | null>(null)

  return (
    <Card>
      <CardHeader className="flex-row items-start justify-between gap-4">
        <div className="space-y-1.5">
          <CardTitle>{t('connections.title')}</CardTitle>
          <CardDescription>{t('connections.description')}</CardDescription>
        </div>
        <Button
          size="sm"
          onClick={() => {
            setEditing(null)
            setDialogOpen(true)
          }}
        >
          <Plus /> {t('connections.add')}
        </Button>
      </CardHeader>
      <CardContent>
        <ErrorMessage error={error ?? test.error} className="mb-3" />
        {isLoading ? (
          <Skeleton className="h-14" />
        ) : connections?.length ? (
          <ul className="divide-y rounded-lg border">
            {connections.map((c) => (
              <li key={c.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
                <Database className="text-muted-foreground size-4 shrink-0" aria-hidden />
                <div className="min-w-0 flex-1">
                  <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm font-medium">
                    {c.name} <ConnectionStatusBadge status={c.status} />
                  </p>
                  <p className="text-muted-foreground truncate font-mono text-xs" dir="ltr">
                    {c.username}@{c.host}:{c.port}/{c.database}
                  </p>
                  <p className="text-muted-foreground text-xs">
                    {c.last_checked_at
                      ? t('connections.lastChecked', { date: formatDateTime(c.last_checked_at) })
                      : t('connections.neverChecked')}
                    {c.last_error && <span className="text-destructive"> · {c.last_error}</span>}
                  </p>
                </div>
                <div className="flex gap-1">
                  <Button
                    variant="outline"
                    size="sm"
                    loading={test.isPending && test.variables === c.id}
                    onClick={() =>
                      test.mutate(c.id, {
                        onSuccess: (r) =>
                          r.status === 'healthy'
                            ? toast.success(r.message)
                            : toast.error(r.message),
                      })
                    }
                  >
                    {!(test.isPending && test.variables === c.id) && <RefreshCw />}{' '}
                    {t('connections.test')}
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={t('connections.edit')}
                    onClick={() => {
                      setEditing(c)
                      setDialogOpen(true)
                    }}
                  >
                    <Pencil />
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={t('connections.deleteTitle')}
                    onClick={() => setDeleting(c)}
                  >
                    <Trash2 />
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-muted-foreground rounded-lg border border-dashed px-4 py-6 text-center text-sm">
            {t('connections.empty')}
          </p>
        )}
      </CardContent>
      <ConnectionDialog
        projectId={projectId}
        connection={editing}
        open={dialogOpen}
        onOpenChange={setDialogOpen}
      />
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(o) => !o && setDeleting(null)}
        title={t('connections.deleteTitle')}
        description={t('connections.deleteConfirm', { name: deleting?.name ?? '' })}
        confirmLabel={t('common.delete')}
        loading={remove.isPending}
        error={remove.error}
        onConfirm={() =>
          deleting &&
          remove.mutate(deleting.id, {
            onSuccess: () => {
              toast.success(t('connections.deleted'))
              setDeleting(null)
            },
          })
        }
      />
    </Card>
  )
}
