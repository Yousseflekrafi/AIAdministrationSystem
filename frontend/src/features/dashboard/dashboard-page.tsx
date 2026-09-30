import { ArrowRight, ShieldCheck } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Card, CardContent } from '@/components/ui/card'
import { PageHeader, Skeleton } from '@/components/ui/misc'
import { useActiveOrganization, useMembers } from '@/features/organizations/api'
import { useProjects } from '@/features/projects/api'
import { ProjectCard } from '@/features/projects/projects-page'
import { useAuthStore } from '@/stores/auth-store'

function Stat({ label, value }: { label: string; value: string | number | undefined }) {
  return (
    <Card>
      <CardContent>
        <p className="text-muted-foreground text-sm">{label}</p>
        {value === undefined ? (
          <Skeleton className="mt-2 h-7 w-16" />
        ) : (
          <p className="mt-1 text-2xl font-semibold tracking-tight">{value}</p>
        )}
      </CardContent>
    </Card>
  )
}

export function DashboardPage() {
  const { t } = useTranslation()
  const user = useAuthStore((s) => s.user)
  const { organization } = useActiveOrganization()
  const { data: projects } = useProjects(organization?.id)
  const { data: members } = useMembers(organization?.id)
  const firstName = user?.full_name.split(' ')[0] ?? ''

  return (
    <>
      <PageHeader
        title={t('dashboard.welcome', { name: firstName })}
        description={t('dashboard.subtitle', { org: organization?.name ?? '' })}
      />
      <div className="grid gap-4 sm:grid-cols-3">
        <Stat label={t('dashboard.projects')} value={projects?.length} />
        <Stat label={t('dashboard.members')} value={members?.length} />
        <Stat
          label={t('dashboard.yourRole')}
          value={organization ? t(`roles.${organization.role}`) : undefined}
        />
      </div>

      <div className="bg-accent/50 mt-6 flex gap-3 rounded-xl border p-4">
        <ShieldCheck className="text-primary mt-0.5 size-5 shrink-0" aria-hidden />
        <div>
          <p className="font-medium">{t('dashboard.principleTitle')}</p>
          <p className="text-muted-foreground text-sm">{t('dashboard.principle')}</p>
        </div>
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
