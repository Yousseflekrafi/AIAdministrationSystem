import { useQueries } from '@tanstack/react-query'
import { ArrowRight, Database } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Card } from '@/components/ui/card'
import { EmptyState, PageHeader, Skeleton } from '@/components/ui/misc'
import { useActiveOrganization } from '@/features/organizations/api'
import { useProjects } from '@/features/projects/api'
import { OperationBadges } from '@/features/resources/resources-card'
import { api } from '@/lib/api'
import type { ResourceSummary } from '@/lib/types'

export function DataIndexPage() {
  const { t } = useTranslation()
  const { organization } = useActiveOrganization()
  const { data: projects = [], isLoading } = useProjects(organization?.id)
  const results = useQueries({
    queries: projects.map((p) => ({
      queryKey: ['resources', p.id],
      queryFn: ({ signal }: { signal: AbortSignal }) =>
        api<ResourceSummary[]>(`/projects/${p.id}/resources`, { signal }),
    })),
  })
  const loading = isLoading || results.some((r) => r.isLoading)
  const groups = projects
    .map((p, i) => ({
      project: p,
      resources: (results[i]?.data ?? []).filter((r) => r.enabled && r.operations.length > 0),
    }))
    .filter((g) => g.resources.length > 0)

  return (
    <>
      <PageHeader title={t('data.title')} description={t('data.description')} />
      {loading ? (
        <Skeleton className="h-40" />
      ) : groups.length === 0 ? (
        <EmptyState icon={<Database />} title={t('data.noResources')} />
      ) : (
        <div className="grid gap-6">
          {groups.map(({ project, resources }) => (
            <section key={project.id}>
              <h2 className="text-muted-foreground mb-2 text-sm font-medium">{project.name}</h2>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {resources.map((r) => (
                  <Link key={r.id} to={`/app/data/${r.id}`}>
                    <Card className="hover:border-primary/40 flex items-center gap-3 p-4 transition-colors">
                      <div className="bg-accent text-accent-foreground flex size-9 items-center justify-center rounded-lg">
                        <Database className="size-4" aria-hidden />
                      </div>
                      <div className="min-w-0 flex-1 space-y-1">
                        <p className="truncate font-medium">{r.label}</p>
                        <OperationBadges operations={r.operations} />
                      </div>
                      <ArrowRight
                        className="text-muted-foreground size-4 rtl:rotate-180"
                        aria-hidden
                      />
                    </Card>
                  </Link>
                ))}
              </div>
            </section>
          ))}
        </div>
      )}
    </>
  )
}
