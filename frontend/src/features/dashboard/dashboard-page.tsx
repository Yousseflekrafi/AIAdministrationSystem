import { Activity, AlertCircle, ArrowRight, Database, ShieldCheck, Users } from 'lucide-react'
import { useCallback, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import type { ChartTokens } from '@/components/charts/tokens'
import { PageHeader } from '@/components/ui/misc'
import { StatTile } from '@/components/ui/stat-tile'
import { sumPoints } from '@/lib/series'
import { PinnedViews } from '@/features/saved-views/pinned-views'
import { ActivityFeed } from '@/features/activity/activity-feed'
import { EventsDialog } from '@/features/activity/events-dialog'
import { useOrganizationAnalytics } from '@/features/analytics/api'
import {
  ActivityChart,
  OperationsChart,
  RankedChart,
  StackedDailyChart,
} from '@/features/analytics/charts'
import { type ActivityFilters, useDataOverview } from '@/features/data/overview-api'
import { dayFilters } from '@/features/data/drill-filters'
import { RecordsDialog, type RecordsDrill } from '@/features/data/records-dialog'
import { RoleMembersDialog } from '@/features/organizations/role-members-dialog'
import { formatDate } from '@/lib/format'
import { useActiveOrganization, useCan } from '@/features/organizations/api'
import { useProjects } from '@/features/projects/api'
import { useProjectStats } from '@/features/projects/project-stats'
import { ProjectCard } from '@/features/projects/projects-page'
import { useAuthStore } from '@/stores/auth-store'

export function DashboardPage() {
  const { t } = useTranslation()
  const user = useAuthStore((s) => s.user)
  const { organization } = useActiveOrganization()
  const canAudit = useCan('audit.read')
  const { data: projects } = useProjects(organization?.id)
  const { data: analytics, isLoading } = useOrganizationAnalytics(organization?.id)
  const { data: cards = [], isLoading: cardsLoading } = useDataOverview(organization?.id)
  const projectStats = useProjectStats()
  const firstName = user?.full_name.split(' ')[0] ?? ''
  const [events, setEvents] = useState<{ title: string; filters: ActivityFilters } | null>(null)
  const [records, setRecords] = useState<{
    drill: RecordsDrill
    alternatives: { drill: RecordsDrill; count: number }[]
  } | null>(null)
  const [role, setRole] = useState<string | null>(null)
  const dayLabel = (day: string) => formatDate(day, { dateStyle: 'full', timeZone: 'UTC' })
  const roles = useMemo(
    () => (analytics?.members_by_role ?? []).map((r) => ({ ...r, label: t(`roles.${r.name}`) })),
    [analytics, t],
  )

  const trending = useMemo(
    () =>
      cards
        .filter((c) => c.trend)
        .sort((a, b) => (b.trend?.this_week ?? 0) - (a.trend?.this_week ?? 0))
        .slice(0, 3),
    [cards],
  )
  const dates = trending[0]?.trend?.points.map((p) => p.date) ?? []
  // Fixed categorical order (slots 1-3), assigned to the busiest resources.
  const trendSeries = useCallback(
    (tk: ChartTokens) =>
      trending.map((c, i) => ({
        name: c.label,
        values: c.trend?.points.map((p) => p.count) ?? [],
        color: tk.series[i] ?? tk.series[0],
      })),
    [trending],
  )
  const withTrend = cards.filter((c) => c.trend)
  const thisWeek = withTrend.reduce((n, c) => n + (c.trend?.this_week ?? 0), 0)
  const lastWeek = withTrend.reduce((n, c) => n + (c.trend?.last_week ?? 0), 0)
  const attention = cards.reduce(
    (n, c) => n + (c.status?.items.reduce((m, s) => m + s.count, 0) ?? 0),
    0,
  )
  const members = roles.reduce((n, r) => n + r.count, 0)
  const openNewRecords = (day: string) => {
    const options = trending
      .filter((c) => c.trend)
      .map((c) => ({
        count: c.trend?.points.find((p) => p.date === day)?.count ?? 0,
        drill: {
          resourceId: c.id,
          resourceLabel: c.label,
          title: t('drill.newRecordsOn', { date: dayLabel(day) }),
          filters: dayFilters(c.trend?.field ?? '', day),
        },
      }))
      .sort((a, b) => b.count - a.count)
    if (options[0]) setRecords({ drill: options[0].drill, alternatives: options })
  }

  return (
    <>
      <PageHeader
        title={t('dashboard.welcome', { name: firstName })}
        description={t('dashboard.subtitle', { org: organization?.name ?? '' })}
      />
      {organization && <PinnedViews organizationId={organization.id} />}

      <div className="mb-4 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatTile
          icon={<Database />}
          label={t('analytics.kpi.records')}
          value={cardsLoading ? undefined : cards.reduce((n, c) => n + (c.record_count ?? 0), 0)}
          footer={t('analytics.kpi.acrossResources', { count: cards.length })}
        />
        <StatTile
          icon={<Activity />}
          label={t('analytics.kpi.newThisWeek')}
          value={cardsLoading ? undefined : thisWeek}
          delta={lastWeek ? ((thisWeek - lastWeek) / lastWeek) * 100 : null}
          deltaLabel={t('analytics.kpi.vsLastWeek')}
          points={sumPoints(withTrend.map((c) => c.trend?.points ?? []))}
        />
        <StatTile
          icon={<AlertCircle />}
          label={t('analytics.kpi.needsAttention')}
          value={cardsLoading ? undefined : attention}
          footer={t('analytics.kpi.attentionHint')}
        />
        <StatTile
          icon={<Users />}
          label={t('dashboard.team')}
          value={isLoading ? undefined : members}
          footer={
            <Link to="/app/settings/team" className="hover:text-foreground">
              {t('dashboard.manageTeam')}
            </Link>
          }
        />
      </div>

      <EventsDialog
        filters={events?.filters ?? null}
        title={events?.title ?? ''}
        onClose={() => setEvents(null)}
      />
      <RecordsDialog
        drill={records?.drill ?? null}
        alternatives={records?.alternatives}
        onSwitch={(drill) => setRecords((r) => (r ? { ...r, drill } : r))}
        onClose={() => setRecords(null)}
      />
      <RoleMembersDialog role={role} onClose={() => setRole(null)} />
      <div className="mb-4 grid gap-4 xl:grid-cols-2">
        {trending.length > 0 && (
          <StackedDailyChart
            title={t('dashboard.newRecords')}
            caption={t('dashboard.newRecordsCaption')}
            dates={dates}
            series={trendSeries}
            onDayClick={openNewRecords}
          />
        )}
        {(isLoading || analytics?.activity) && (
          <ActivityChart
            data={analytics?.activity ?? undefined}
            loading={isLoading}
            caption={t('drill.clickDay')}
            onDayClick={(day) =>
              setEvents({
                title: t('drill.eventsOn', { date: dayLabel(day) }),
                filters: { scope: canAudit ? 'all' : 'data', day },
              })
            }
          />
        )}
        {analytics?.operations && (
          <OperationsChart
            data={analytics.operations}
            onDayClick={(day) =>
              setEvents({
                title: t('drill.changesOn', { date: dayLabel(day) }),
                filters: { scope: canAudit ? 'all' : 'data', day, action: 'records.' },
              })
            }
          />
        )}
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <ActivityFeed
          className="xl:col-span-2"
          scope={canAudit ? 'all' : 'data'}
          title={canAudit ? t('activity.teamActivity') : t('activity.recentChanges')}
          limit={8}
        />
        <div className="grid gap-4">
          <RankedChart
            title={t('charts.teamByRole')}
            items={roles}
            caption={t('charts.teamCaption')}
            loading={isLoading}
            onItemClick={(item) => setRole(item.name)}
          />
          {!canAudit && (
            <div className="bg-accent/50 flex gap-3 rounded-xl border p-4">
              <ShieldCheck className="text-primary mt-0.5 size-5 shrink-0" aria-hidden />
              <div>
                <p className="font-medium">{t('dashboard.principleTitle')}</p>
                <p className="text-muted-foreground text-sm">{t('dashboard.principle')}</p>
              </div>
            </div>
          )}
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
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
          {projects.slice(0, 4).map((project) => (
            <ProjectCard key={project.id} project={project} stats={projectStats.get(project.id)} />
          ))}
        </div>
      ) : (
        <p className="text-muted-foreground text-sm">{t('projects.emptyDescription')}</p>
      )}
    </>
  )
}
