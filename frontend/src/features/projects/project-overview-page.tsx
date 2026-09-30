import { Database, LayoutGrid, Sparkles, Table2 } from 'lucide-react'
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
import { useCan } from '@/features/organizations/api'

import { useDeleteProject, useProject } from './api'

const STEPS = [
  { key: 'connect', icon: Database, phase: 'Phase 2' },
  { key: 'resources', icon: Table2, phase: 'Phase 2' },
  { key: 'panel', icon: LayoutGrid, phase: 'Phase 3' },
  { key: 'ask', icon: Sparkles, phase: 'Phase 5' },
] as const

export function ProjectOverviewPage() {
  const { t } = useTranslation()
  const { projectId } = useParams()
  const navigate = useNavigate()
  const { data: project, isLoading, error } = useProject(projectId)
  const canDelete = useCan('project.delete')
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

      <Card>
        <CardHeader>
          <CardTitle>{t('projects.setup')}</CardTitle>
        </CardHeader>
        <CardContent>
          <ol className="divide-y">
            {STEPS.map((step, index) => (
              <li key={step.key} className="flex items-start gap-4 py-4 first:pt-0 last:pb-0">
                <div className="bg-muted text-muted-foreground flex size-9 shrink-0 items-center justify-center rounded-full text-sm font-medium">
                  {index + 1}
                </div>
                <div className="min-w-0 flex-1">
                  <p className="flex flex-wrap items-center gap-2 font-medium">
                    <step.icon className="text-muted-foreground size-4" aria-hidden />
                    {t(`projects.steps.${step.key}`)}
                    <Badge>{t('common.plannedFor', { phase: step.phase })}</Badge>
                  </p>
                  <p className="text-muted-foreground mt-1 text-sm">
                    {t(`projects.steps.${step.key}Description`)}
                  </p>
                </div>
              </li>
            ))}
          </ol>
        </CardContent>
      </Card>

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
