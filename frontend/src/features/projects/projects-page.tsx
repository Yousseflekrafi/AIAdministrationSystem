import { FolderKanban, Plus } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'
import { ErrorMessage } from '@/components/ui/error-message'
import { EmptyState, PageHeader, Skeleton } from '@/components/ui/misc'
import { useActiveOrganization, useCan } from '@/features/organizations/api'
import { formatDate } from '@/lib/format'
import type { Project } from '@/lib/types'

import { useProjects } from './api'
import { CreateProjectDialog } from './create-project-dialog'

export function ProjectCard({ project }: { project: Project }) {
  const { t } = useTranslation()
  return (
    <Link
      to={`/app/projects/${project.id}`}
      className="bg-card hover:border-primary/40 group flex flex-col gap-3 rounded-xl border p-5 shadow-xs transition-colors"
    >
      <div className="flex items-center gap-3">
        <div className="bg-accent text-accent-foreground flex size-9 items-center justify-center rounded-lg">
          <FolderKanban className="size-4" aria-hidden />
        </div>
        <div className="min-w-0">
          <p className="truncate font-medium">{project.name}</p>
          <p className="text-muted-foreground truncate font-mono text-xs">{project.slug}</p>
        </div>
      </div>
      {project.description && (
        <p className="text-muted-foreground line-clamp-2 text-sm">{project.description}</p>
      )}
      <p className="text-muted-foreground mt-auto text-xs">
        {t('projects.createdOn', { date: formatDate(project.created_at) })}
      </p>
    </Link>
  )
}

export function ProjectsPage() {
  const { t } = useTranslation()
  const { organization } = useActiveOrganization()
  const canCreate = useCan('project.create')
  const { data: projects, isLoading, error } = useProjects(organization?.id)
  const [creating, setCreating] = useState(false)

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
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 3 }, (_, i) => (
            <Skeleton key={i} className="h-32 rounded-xl" />
          ))}
        </div>
      ) : projects?.length ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {projects.map((project) => (
            <ProjectCard key={project.id} project={project} />
          ))}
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
