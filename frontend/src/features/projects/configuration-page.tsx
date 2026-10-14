import { Settings2 } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { EmptyState, PageHeader, Skeleton } from '@/components/ui/misc'
import { ConnectionsCard } from '@/features/connections/connections-card'
import { useActiveOrganization, useCan } from '@/features/organizations/api'
import { ResourcesCard } from '@/features/resources/resources-card'

import { useProjects } from './api'

/** Connections and resources for every project of the organization in one place. */
export function ConfigurationPage() {
  const { t } = useTranslation()
  const { organization } = useActiveOrganization()
  const canConfigure = useCan('resource.configure')
  const canConnect = useCan('connection.manage')
  const { data: projects, isLoading } = useProjects(organization?.id)

  if (!canConfigure) {
    return (
      <>
        <PageHeader title={t('configuration.title')} />
        <EmptyState icon={<Settings2 />} title={t('configuration.noAccess')} />
      </>
    )
  }
  return (
    <>
      <PageHeader title={t('configuration.title')} description={t('configuration.description')} />
      {isLoading ? (
        <Skeleton className="h-40" />
      ) : projects?.length ? (
        <div className="grid gap-10">
          {projects.map((p) => (
            <section key={p.id} className="grid gap-4">
              <h2 className="text-lg font-semibold">{p.name}</h2>
              {canConnect && <ConnectionsCard projectId={p.id} />}
              <ResourcesCard projectId={p.id} canConfigure={canConfigure} />
            </section>
          ))}
        </div>
      ) : (
        <EmptyState
          icon={<Settings2 />}
          title={t('projects.emptyTitle')}
          description={t('projects.emptyDescription')}
        />
      )}
    </>
  )
}
