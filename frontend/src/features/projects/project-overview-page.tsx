import { CheckCircle2 } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate, useParams } from 'react-router'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { ErrorMessage } from '@/components/ui/error-message'
import { Input } from '@/components/ui/input'
import { Badge, PageHeader, Skeleton } from '@/components/ui/misc'
import { useConnections } from '@/features/connections/api'
import { ConnectionsCard } from '@/features/connections/connections-card'
import { useCan } from '@/features/organizations/api'
import { useResources } from '@/features/resources/api'
import { ResourcesCard } from '@/features/resources/resources-card'

import { useDeleteProject, useProject } from './api'

function SetupStep({
  index,
  done,
  title,
  description,
  badge,
}: {
  index: number
  done: boolean
  title: string
  description: string
  badge?: string
}) {
  const { t } = useTranslation()
  return (
    <li className="flex items-start gap-4 py-4 first:pt-0 last:pb-0">
      <div
        className={`flex size-8 shrink-0 items-center justify-center rounded-full text-sm font-medium ${done ? 'bg-success/15 text-success' : 'bg-muted text-muted-foreground'}`}
      >
        {done ? <CheckCircle2 className="size-4" /> : index}
      </div>
      <div className="min-w-0 flex-1">
        <p className="flex flex-wrap items-center gap-2 font-medium">
          {title}
          <Badge tone={done ? 'success' : 'neutral'}>
            {badge ?? (done ? t('projects.setupDone') : t('projects.setupTodo'))}
          </Badge>
        </p>
        <p className="text-muted-foreground mt-1 text-sm">{description}</p>
      </div>
    </li>
  )
}

export function ProjectOverviewPage() {
  const { t } = useTranslation()
  const { projectId } = useParams()
  const navigate = useNavigate()
  const { data: project, isLoading, error } = useProject(projectId)
  const canDelete = useCan('project.delete')
  const canManageConnections = useCan('connection.manage')
  const canConfigure = useCan('resource.configure')
  const { data: connections } = useConnections(projectId, canManageConnections)
  const { data: resources } = useResources(projectId)
  const hasConnection = canManageConnections
    ? Boolean(connections?.length)
    : Boolean(resources?.length)
  const hasResources = Boolean(resources?.length)
  const remove = useDeleteProject()
  const [confirming, setConfirming] = useState(false)
  const [confirmText, setConfirmText] = useState('')

  if (isLoading) return <Skeleton className="h-40 rounded-xl" />
  if (error || !project) return <ErrorMessage error={error} />

  return (
    <>
      <PageHeader
        title={project.name}
        description={project.description ?? t('projects.overview')}
      />

      <Card className="mb-6">
        <CardHeader>
          <CardTitle>{t('projects.setup')}</CardTitle>
        </CardHeader>
        <CardContent>
          <ol className="divide-y">
            <SetupStep
              index={1}
              done={hasConnection}
              title={t('projects.steps.connect')}
              description={t('projects.steps.connectDescription')}
            />
            <SetupStep
              index={2}
              done={hasResources}
              title={t('projects.steps.resources')}
              description={t('projects.steps.resourcesDescription')}
            />
            <SetupStep
              index={3}
              done={hasResources}
              title={t('projects.stepsLive.panel')}
              description={t('projects.stepsLive.panelDescription')}
            />
            <SetupStep
              index={4}
              done={false}
              title={t('projects.steps.ask')}
              description={t('projects.steps.askDescription')}
              badge={t('common.plannedFor', { phase: 'Phase 5' })}
            />
          </ol>
        </CardContent>
      </Card>

      <div className="grid gap-6">
        {canManageConnections && <ConnectionsCard projectId={project.id} />}
        <ResourcesCard projectId={project.id} canConfigure={canConfigure} />
      </div>

      {canDelete && (
        <Card className="border-destructive/30 mt-6">
          <CardHeader>
            <CardTitle>{t('projects.danger')}</CardTitle>
            <CardDescription>{t('projects.deleteDescription')}</CardDescription>
          </CardHeader>
          <CardContent>
            <Button variant="destructive" onClick={() => setConfirming(true)}>
              {t('projects.deleteTitle')}
            </Button>
          </CardContent>
        </Card>
      )}

      <Dialog
        open={confirming}
        onOpenChange={(open) => {
          setConfirming(open)
          setConfirmText('')
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t('projects.deleteTitle')}</DialogTitle>
            <DialogDescription>{t('projects.deleteDescription')}</DialogDescription>
          </DialogHeader>
          <ErrorMessage error={remove.error} />
          <label className="grid gap-2 text-sm">
            {t('projects.deleteConfirm', { name: project.name })}
            <Input value={confirmText} onChange={(e) => setConfirmText(e.target.value)} autoFocus />
          </label>
          <DialogFooter>
            <Button variant="outline" onClick={() => setConfirming(false)}>
              {t('common.cancel')}
            </Button>
            <Button
              variant="destructive"
              disabled={confirmText !== project.name}
              loading={remove.isPending}
              onClick={() =>
                remove.mutate(project, {
                  onSuccess: () => {
                    toast.success(t('projects.deleted'))
                    void navigate('/app/projects', { replace: true })
                  },
                })
              }
            >
              {t('common.delete')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}
