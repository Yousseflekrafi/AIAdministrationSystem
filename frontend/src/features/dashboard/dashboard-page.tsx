import { ArrowRight, ShieldCheck } from 'lucide-react'
import { useMemo } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { PageHeader } from '@/components/ui/misc'
import { useOrganizationAnalytics } from '@/features/analytics/api'
import { ActivityChart, OperationsChart, RankedChart } from '@/features/analytics/charts'
import { useActiveOrganization } from '@/features/organizations/api'
import { useProjects } from '@/features/projects/api'
import { ProjectCard } from '@/features/projects/projects-page'
import { useAuthStore } from '@/stores/auth-store'

export function DashboardPage() {
  const { t } = useTranslation()
  const user = useAuthStore((s) => s.user)
  const { organization } = useActiveOrganization()
  const { data: projects } = useProjects(organization?.id)
  const { data: analytics, isLoading } = useOrganizationAnalytics(organization?.id)
  const firstName = user?.full_name.split(' ')[0] ?? ''
  const roles = useMemo(
    () => (analytics?.members_by_role ?? []).map((r) => ({ ...r, label: t(`roles.${r.name}`) })),
    [analytics, t],
  )
  const resources = analytics?.resources_by_project ?? []

  return (
    <>
      <PageHeader
        title={t('dashboard.welcome', { name: firstName })}
        description={t('dashboard.subtitle', { org: organization?.name ?? '' })}
      />

      {(isLoading || analytics?.activity) && (
        <div className="mb-4 grid gap-4 lg:grid-cols-2">
          <ActivityChart data={analytics?.activity ?? undefined} loading={isLoading} />
          {analytics?.operations && <OperationsChart data={analytics.operations} />}
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-3">
        <RankedChart
          title={t('charts.teamByRole')}
          items={roles}
          caption={t('charts.teamCaption')}
          loading={isLoading}
        />
        <RankedChart
          title={t('charts.resourcesByProject')}
          items={resources}
          caption={t('charts.resourcesCaption')}
          loading={isLoading}
        />
        {analytics?.top_actions ? (
          <RankedChart
            title={t('charts.topActions')}
            items={analytics.top_actions}
            showTotal={false}
          />
        ) : (
          <div className="bg-accent/50 flex gap-3 rounded-xl border p-4">
            <ShieldCheck className="text-primary mt-0.5 size-5 shrink-0" aria-hidden />
            <div>
              <p className="font-medium">{t('dashboard.principleTitle')}</p>
              <p className="text-muted-foreground text-sm">{t('dashboard.principle')}</p>
            </div>
          </div>
        )}
      </div>

      <div className="mt-8 mb-3 flex items-center justify-between">
        <h2 className="font-semibold">{t('dashboard.recentProjects')}</h2>
        <Link
          to="/app/projects"
          className="text-muted-foreground hover:text-foreground flex items-center gap-1 text-sm"
        >
          {t('dashboard.viewAll')} <ArrowRight className="size-3.5 rtl:rotate-180" aria-hidden />
        </Link>
      </div>
      {projects?.length ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {projects.slice(0, 3).map((project) => (
            <ProjectCard key={project.id} project={project} />
          ))}
        </div>
      ) : (
        <p className="text-muted-foreground text-sm">{t('projects.emptyDescription')}</p>
      )}
    </>
  )
}
