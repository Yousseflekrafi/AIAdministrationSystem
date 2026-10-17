import { AlertCircle, Database, FolderKanban, Plus } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Sparkline } from '@/components/charts/sparkline'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { ErrorMessage } from '@/components/ui/error-message'
import { EmptyState, PageHeader, Skeleton } from '@/components/ui/misc'
import { FilterInput, ViewToggle } from '@/components/ui/toolbar'
import { VIEW_MODES } from '@/components/ui/view-mode'
import { useActorLabel } from '@/features/activity/labels'
import { useActiveOrganization, useCan } from '@/features/organizations/api'
import { formatDate, formatDateTime, formatNumber, formatRelative } from '@/lib/format'
import type { Project } from '@/lib/types'
import { usePersistentState } from '@/lib/use-persistent-state'

import { useProjects } from './api'
import { type ProjectStats, useProjectStats } from './project-stats'
import { CreateProjectDialog } from './create-project-dialog'

function StatsLine({ stats }: { stats: ProjectStats | undefined }) {
  const { t } = useTranslation()
  if (!stats) return <p className="text-muted-foreground text-xs">{t('projects.noResourcesYet')}</p>
  return (
    <p className="text-sm">
      <span className="font-semibold">{formatNumber(stats.records)}</span>{' '}
      <span className="text-muted-foreground">
        {t('browser.records', { count: stats.records })} ·{' '}
        {t('projects.resourceCount', { count: stats.resources })}
      </span>
      {stats.attention > 0 && (
        <span className="text-muted-foreground">
          {' · '}
          <span className="text-foreground font-medium">{formatNumber(stats.attention)}</span>{' '}
          {t('projects.needAttention')}
        </span>
      )}
    </p>
  )
}

function LastChange({ stats }: { stats: ProjectStats | undefined }) {
  const { t } = useTranslation()
  const actor = useActorLabel()
  if (!stats?.last) return <span>{t('browser.noChanges')}</span>
  return (
    <span title={formatDateTime(stats.last.at)}>
      {t('browser.updated', { when: formatRelative(stats.last.at), who: actor(stats.last) })}
    </span>
  )
}

export function ProjectCard({ project, stats }: { project: Project; stats?: ProjectStats }) {
  const { t } = useTranslation()
  return (
    <Link
      to={`/app/projects/${project.id}`}
      className="bg-card hover:border-primary/40 group flex flex-col gap-3 rounded-xl border p-5 shadow-xs transition-[border-color,box-shadow] hover:shadow-md"
    >
      <div className="flex items-center gap-3">
        <div className="bg-accent text-accent-foreground flex size-9 items-center justify-center rounded-lg">
          <FolderKanban className="size-4" aria-hidden />
        </div>
        <div className="min-w-0 flex-1">
          <p className="truncate font-medium">{project.name}</p>
          <p className="text-muted-foreground truncate font-mono text-xs">{project.slug}</p>
        </div>
        {stats?.errors ? (
          <AlertCircle
            className="text-destructive size-4"
            aria-label={t('projects.connectionProblem')}
          />
        ) : null}
      </div>
      {project.description && (
        <p className="text-muted-foreground line-clamp-2 text-sm">{project.description}</p>
      )}
      <StatsLine stats={stats} />
      {stats && stats.points.length > 1 && (
        <Sparkline
          points={stats.points}
          label={t('projects.newRecords', { project: project.name })}
          width={160}
        />
      )}
      <p className="text-muted-foreground mt-auto flex flex-wrap gap-x-2 border-t pt-3 text-xs">
        <LastChange stats={stats} />
        <span aria-hidden>·</span>
        <span>{t('projects.createdOn', { date: formatDate(project.created_at) })}</span>
      </p>
    </Link>
  )
}

export function ProjectsPage() {
  const { t } = useTranslation()
  const { organization } = useActiveOrganization()
  const canCreate = useCan('project.create')
  const { data: projects, isLoading, error } = useProjects(organization?.id)
  const stats = useProjectStats()
  const [creating, setCreating] = useState(false)
  const [filter, setFilter] = useState('')
  const [view, setView] = usePersistentState('aap-projects-view', 'grid', VIEW_MODES)
  const visible = (projects ?? []).filter((p) =>
    `${p.name} ${p.slug} ${p.description ?? ''}`
      .toLowerCase()
      .includes(filter.trim().toLowerCase()),
  )

  const createButton = canCreate && (
    <Button onClick={() => setCreating(true)}>
      <Plus /> {t('projects.new')}
    </Button>
  )

  return (
    <>
      <PageHeader
        title={t('projects.title')}
        description={t('projects.description')}
        actions={createButton}
      />
      <ErrorMessage error={error} />
      {isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
          {Array.from({ length: 3 }, (_, i) => (
            <Skeleton key={i} className="h-40 rounded-xl" />
          ))}
        </div>
      ) : projects?.length ? (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <FilterInput value={filter} onChange={setFilter} placeholder={t('projects.filter')} />
            <span className="text-muted-foreground text-sm">
              {t('projects.count', { count: visible.length })}
            </span>
            <div className="ms-auto">
              <ViewToggle value={view} onChange={setView} />
            </div>
          </div>
          {visible.length === 0 ? (
            <EmptyState icon={<FolderKanban />} title={t('common.noResults')} />
          ) : view === 'grid' ? (
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
              {visible.map((project) => (
                <ProjectCard key={project.id} project={project} stats={stats.get(project.id)} />
              ))}
            </div>
          ) : (
            <Card className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="text-muted-foreground border-b text-xs">
                  <tr>
                    {[
                      t('projects.col.name'),
                      t('projects.col.data'),
                      t('browser.col.trend'),
                      t('browser.col.lastChange'),
                    ].map((h) => (
                      <th key={h} className="px-3 py-2.5 text-start font-medium">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {visible.map((project) => {
                    const s = stats.get(project.id)
                    return (
                      <tr key={project.id} className="hover:bg-accent/30">
                        <td className="px-3 py-2.5">
                          <Link
                            to={`/app/projects/${project.id}`}
                            className="flex items-center gap-2 font-medium hover:underline"
                          >
                            <Database className="text-muted-foreground size-4" aria-hidden />{' '}
                            {project.name}
                          </Link>
                        </td>
                        <td className="px-3 py-2.5">
                          <StatsLine stats={s} />
                        </td>
                        <td className="px-3 py-2.5">
                          {s && s.points.length > 1 && (
                            <Sparkline
                              points={s.points}
                              label={t('projects.newRecords', { project: project.name })}
                            />
                          )}
                        </td>
                        <td className="text-muted-foreground px-3 py-2.5 text-xs whitespace-nowrap">
                          <LastChange stats={s} />
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </Card>
          )}
        </div>
      ) : (
        <EmptyState
          icon={<FolderKanban />}
          title={t('projects.emptyTitle')}
          description={t('projects.emptyDescription')}
          action={createButton}
        />
      )}
      {organization && (
        <CreateProjectDialog
          organizationId={organization.id}
          open={creating}
          onOpenChange={setCreating}
        />
      )}
    </>
  )
}
