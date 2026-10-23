import { CheckCheck, Megaphone, RefreshCw, Search } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'
import { toast } from 'sonner'

import type { ChartTokens } from '@/components/charts/tokens'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Checkbox } from '@/components/ui/checkbox'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { ErrorMessage } from '@/components/ui/error-message'
import { Input, NativeSelect } from '@/components/ui/input'
import { Badge, PageHeader, Skeleton } from '@/components/ui/misc'
import { ConnectionStatusBadge, ServiceStatus } from '@/components/ui/status-badge'
import { usePlatformAnalytics } from '@/features/analytics/api'
import { ActivityChart, DailyLineChart, RankedChart } from '@/features/analytics/charts'
import { AuditTable } from '@/features/security/audit-table'
import { formatDate, formatDateTime } from '@/lib/format'

import {
  type AdminUser,
  type ServiceHealth,
  useAdminAction,
  useChangePlan,
  useAdminAudit,
  useAdminCan,
  useAdminOrganization,
  useAdminOrganizations,
  useAdminOverview,
  useAdminSystem,
  useAdminUsers,
  useEmbedKeysBilling,
  useOrgAlerts,
  useResolveAlert,
} from './api'
import { AIModelCard } from './ai-model-card'
import { CatalogCard } from '@/features/ai-models/catalog-card'
import { type AlertDraft, MessageOwnerButton, RaiseAlertDialog } from './alert-dialog'
import { ConnectionsDialog } from './connections-dialog'
import { DayUsersDialog } from './day-users-dialog'
import { EmbedKeysTable } from './embed-billing-page'
import { ProblemsDialog } from './problems-dialog'

function Services({ services }: { services: ServiceHealth | undefined }) {
  const { t } = useTranslation()
  return (
    <Card>
      <CardHeader>
        <CardTitle>{t('admin.services')}</CardTitle>
      </CardHeader>
      <CardContent className="grid gap-3 sm:grid-cols-3">
        {(['database', 'redis', 'ai'] as const).map((key) => (
          <div key={key} className="rounded-lg border p-3">
            <p className="text-muted-foreground text-xs">{t(`admin.service.${key}`)}</p>
            {services ? <ServiceStatus value={services[key]} /> : <Skeleton className="mt-1 h-5" />}
          </div>
        ))}
      </CardContent>
    </Card>
  )
}

function SearchBox({
  value,
  onChange,
  placeholder,
}: {
  value: string
  onChange: (v: string) => void
  placeholder: string
}) {
  return (
    <div className="relative mb-4 max-w-sm">
      <Search className="text-muted-foreground absolute start-2.5 top-2.5 size-4" aria-hidden />
      <Input
        className="ps-8"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
      />
    </div>
  )
}

const connectionColor = (item: { name: string }, tk: ChartTokens) =>
  item.name === 'healthy' ? tk.ok : item.name === 'untested' ? tk.neutral : tk.problem

export function AdminOverviewPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [drill, setDrill] = useState<{ kind: 'signup' | 'signin'; day: string } | null>(null)
  const [problemDay, setProblemDay] = useState<string | null>(null)
  const [connectionStatus, setConnectionStatus] = useState<string | null | undefined>(undefined)
  const { data, error } = useAdminOverview()
  const analytics = usePlatformAnalytics()
  const a = analytics.data
  const connections = useMemo(
    () =>
      (a?.connections_by_status ?? [])
        // Only statuses that have connections: every bar opens a non-empty list.
        .filter((c) => c.count > 0)
        .map((c) => ({ ...c, label: t(`connectionStatus.${c.name}`) })),
    [a, t],
  )
  return (
    <>
      <PageHeader
        title={t('admin.overview')}
        description={
          data
            ? t('charts.totals', {
                orgs: data.organizations,
                users: data.users,
                projects: data.projects,
                resources: data.resources,
              })
            : t('admin.subtitle')
        }
      />
      <ErrorMessage error={error ?? analytics.error} className="mb-4" />
      <DayUsersDialog
        kind={drill?.kind ?? 'signup'}
        day={drill?.day ?? null}
        onClose={() => setDrill(null)}
      />
      <ProblemsDialog day={problemDay} onClose={() => setProblemDay(null)} />
      <ConnectionsDialog
        status={connectionStatus ?? null}
        open={connectionStatus !== undefined}
        onClose={() => setConnectionStatus(undefined)}
      />
      <div className="grid gap-4 lg:grid-cols-2">
        <DailyLineChart
          title={t('charts.signups')}
          caption={t('admin.dayUsers.hint', { days: a?.days ?? 30 })}
          data={a?.signups}
          loading={analytics.isLoading}
          chartId="admin-signups"
          onDayClick={(day) => setDrill({ kind: 'signup', day })}
        />
        <DailyLineChart
          title={t('charts.signIns')}
          caption={t('admin.dayUsers.hint', { days: a?.days ?? 30 })}
          data={a?.sign_ins}
          loading={analytics.isLoading}
          chartId="admin-signins"
          onDayClick={(day) => setDrill({ kind: 'signin', day })}
        />
        <ActivityChart
          className="lg:col-span-2"
          title={t('charts.platformActivity')}
          caption={t('admin.problems.hint', { days: a?.days ?? 30 })}
          data={a?.activity}
          loading={analytics.isLoading}
          onDayClick={setProblemDay}
        />
        <RankedChart
          title={t('charts.connectionHealth')}
          items={connections}
          caption={t('admin.connectionsDialog.chartHint')}
          colorFor={connectionColor}
          loading={analytics.isLoading}
          onItemClick={(item) => setConnectionStatus(item.name)}
        />
        <RankedChart
          title={t('charts.topOrganizations')}
          items={a?.top_organizations ?? []}
          showTotal={false}
          loading={analytics.isLoading}
          caption={t('drill.clickBar')}
          onItemClick={(item) =>
            void navigate(`/admin/organizations?search=${encodeURIComponent(item.name)}`)
          }
        />
      </div>
      <div className="mt-4">
        <Services services={data?.services} />
      </div>
    </>
  )
}

export function AdminOrganizationsPage() {
  const { t } = useTranslation()
  const [params] = useSearchParams()
  const [search, setSearch] = useState(() => params.get('search') ?? '')
  const { data, isLoading, error } = useAdminOrganizations(search)
  return (
    <>
      <PageHeader title={t('admin.organizations')} />
      <SearchBox value={search} onChange={setSearch} placeholder={t('admin.searchOrgs')} />
      <ErrorMessage error={error} className="mb-4" />
      <Card className="overflow-x-auto">
        {isLoading ? (
          <Skeleton className="m-5 h-20" />
        ) : (
          <table className="w-full text-sm">
            <thead className="text-muted-foreground border-b text-xs">
              <tr>
                {[
                  'organizations',
                  'owner',
                  'members',
                  'projects',
                  'connections',
                  'status',
                  'created',
                ].map((h) => (
                  <th key={h} className="px-4 py-2.5 text-start font-medium">
                    {t(`admin.${h}`)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y">
              {data?.items.map((o) => (
                <tr key={o.id} className="hover:bg-accent/30">
                  <td className="px-4 py-2.5">
                    <Link
                      to={`/admin/organizations/${o.id}`}
                      className="font-medium hover:underline"
                    >
                      {o.name}
                    </Link>
                    <span className="text-muted-foreground block font-mono text-xs">{o.slug}</span>
                  </td>
                  <td className="text-muted-foreground px-4 py-2.5">{o.owner_email ?? '—'}</td>
                  <td className="px-4 py-2.5 tabular-nums">{o.members}</td>
                  <td className="px-4 py-2.5 tabular-nums">{o.projects}</td>
                  <td className="px-4 py-2.5 tabular-nums">
                    {o.connections}
                    {o.connections_unhealthy > 0 && (
                      <Badge tone="destructive" className="ms-2">
                        {o.connections_unhealthy}
                      </Badge>
                    )}
                  </td>
                  <td className="px-4 py-2.5">
                    <Badge tone={o.status === 'active' ? 'success' : 'warning'}>
                      {t(`admin.orgStatus.${o.status}`)}
                    </Badge>
                  </td>
                  <td className="text-muted-foreground px-4 py-2.5 whitespace-nowrap">
                    {formatDate(o.created_at)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </>
  )
}

export function AdminOrganizationDetailPage() {
  const { t } = useTranslation()
  const { organizationId } = useParams()
  const { data, isLoading, error } = useAdminOrganization(organizationId)
  const action = useAdminAction()
  const changePlan = useChangePlan(organizationId ?? '')
  const canManage = useAdminCan('platform.organizations.manage')
  const canBilling = useAdminCan('platform.billing.read')
  const embedKeys = useEmbedKeysBilling(organizationId, canBilling && Boolean(organizationId))
  const canAlert = useAdminCan('platform.alerts.manage')
  const alerts = useOrgAlerts(organizationId)
  const resolveAlert = useResolveAlert()
  const [alertDraft, setAlertDraft] = useState<AlertDraft | null>(null)
  const [orgDay, setOrgDay] = useState<string | null>(null)
  const [confirm, setConfirm] = useState(false)

  if (isLoading) return <Skeleton className="h-64" />
  if (error || !data) return <ErrorMessage error={error} />
  const org = data.organization
  const suspended = org.status === 'suspended'
  const owner = data.members.find((m) => m.role === 'owner')

  return (
    <>
      <RaiseAlertDialog draft={alertDraft} onClose={() => setAlertDraft(null)} />
      <PageHeader
        title={org.name}
        description={`${org.slug} · ${t('admin.created')} ${formatDate(org.created_at)}`}
        actions={
          <>
            <Badge tone={suspended ? 'warning' : 'success'}>
              {t(`admin.orgStatus.${org.status}`)}
            </Badge>
            {canManage ? (
              <NativeSelect
                aria-label={t('plan.title')}
                className="w-40"
                value={org.plan}
                disabled={changePlan.isPending}
                onChange={(e) =>
                  changePlan.mutate(e.target.value, {
                    onSuccess: () => toast.success(t('plan.changed')),
                  })
                }
              >
                {(['starter', 'team', 'enterprise'] as const).map((p) => (
                  <option key={p} value={p}>
                    {t(`plan.names.${p}`)}
                  </option>
                ))}
              </NativeSelect>
            ) : (
              <Badge tone="primary">{t(`plan.names.${org.plan}`)}</Badge>
            )}
            {canManage && (
              <MessageOwnerButton
                ownerId={owner?.user_id ?? null}
                organizationId={org.id}
                size="default"
              />
            )}
            {canAlert && (
              <Button
                variant="outline"
                onClick={() =>
                  setAlertDraft({ organizationId: org.id, organizationName: org.name })
                }
              >
                <Megaphone /> {t('admin.alerts.alertCompany')}
              </Button>
            )}
            {canManage &&
              (suspended ? (
                <Button
                  variant="outline"
                  loading={action.isPending}
                  onClick={() =>
                    action.mutate(`/organizations/${org.id}/reactivate`, {
                      onSuccess: () => toast.success(t('admin.reactivated')),
                    })
                  }
                >
                  {t('admin.reactivate')}
                </Button>
              ) : (
                <Button variant="destructive" onClick={() => setConfirm(true)}>
                  {t('admin.suspend')}
                </Button>
              ))}
          </>
        }
      />
      <ErrorMessage error={action.error ?? changePlan.error} className="mb-4" />
      <div className="grid gap-6">
        <Card>
          <CardHeader>
            <CardTitle>{t('admin.members')}</CardTitle>
          </CardHeader>
          <CardContent className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-muted-foreground border-b text-xs">
                <tr>
                  <th className="py-2 pe-3 text-start font-medium">{t('auth.email')}</th>
                  <th className="px-3 py-2 text-start font-medium">{t('orgs.role')}</th>
                  <th className="px-3 py-2 text-start font-medium">{t('admin.joined')}</th>
                  <th className="px-3 py-2 text-start font-medium">{t('admin.lastLogin')}</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {data.members.map((m) => (
                  <tr key={m.user_id}>
                    <td className="py-2 pe-3">
                      <span className="font-medium">{m.full_name}</span>
                      <span className="text-muted-foreground block text-xs">{m.email}</span>
                    </td>
                    <td className="px-3 py-2">
                      <Badge tone={m.role === 'owner' ? 'primary' : 'neutral'}>
                        {t(`roles.${m.role}`)}
                      </Badge>
                    </td>
                    <td className="text-muted-foreground px-3 py-2 whitespace-nowrap">
                      {formatDate(m.joined_at)}
                    </td>
                    <td className="text-muted-foreground px-3 py-2 whitespace-nowrap">
                      {m.last_login_at ? formatDateTime(m.last_login_at) : t('admin.never')}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>

        {data.projects.map((p) => (
          <Card key={p.id}>
            <CardHeader>
              <CardTitle>{p.name}</CardTitle>
              <CardDescription>
                {t('admin.resources', { count: p.resources })} · {t('admin.credentialsHidden')}
              </CardDescription>
            </CardHeader>
            <CardContent>
              {p.connections.length === 0 ? (
                <p className="text-muted-foreground text-sm">{t('admin.noConnections')}</p>
              ) : (
                <ul className="divide-y rounded-lg border">
                  {p.connections.map((c) => (
                    <li key={c.id} className="flex flex-wrap items-center gap-3 px-4 py-3 text-sm">
                      <div className="min-w-0 flex-1">
                        <p className="flex items-center gap-3 font-medium">
                          {c.name} <ConnectionStatusBadge status={c.status} />
                        </p>
                        <p className="text-muted-foreground font-mono text-xs" dir="ltr">
                          {c.engine}://{c.host}:{c.port}/{c.database} · ssl={c.ssl_mode}
                        </p>
                        <p className="text-muted-foreground text-xs">
                          {c.last_checked_at
                            ? t('connections.lastChecked', {
                                date: formatDateTime(c.last_checked_at),
                              })
                            : t('connections.neverChecked')}
                          {c.last_error && (
                            <span className="text-destructive"> · {c.last_error}</span>
                          )}
                        </p>
                      </div>
                      <Button
                        variant="outline"
                        size="sm"
                        loading={
                          action.isPending && action.variables === `/connections/${c.id}/check`
                        }
                        onClick={() =>
                          action.mutate(`/connections/${c.id}/check`, {
                            onSuccess: () => toast.success(t('admin.checked')),
                          })
                        }
                      >
                        <RefreshCw /> {t('admin.checkNow')}
                      </Button>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        ))}

        {(alerts.data?.length ?? 0) > 0 && (
          <Card>
            <CardHeader>
              <CardTitle>{t('admin.alerts.historyTitle')}</CardTitle>
              <CardDescription>{t('admin.alerts.historyHint')}</CardDescription>
            </CardHeader>
            <CardContent>
              <ul className="divide-y rounded-lg border">
                {alerts.data?.map((a) => (
                  <li key={a.id} className="flex flex-wrap items-start gap-3 p-3 text-sm">
                    <div className="min-w-0 flex-1 space-y-1">
                      <p className="flex flex-wrap items-center gap-2 font-medium">
                        <Badge
                          tone={
                            a.severity === 'critical'
                              ? 'destructive'
                              : a.severity === 'warning'
                                ? 'warning'
                                : 'neutral'
                          }
                        >
                          {t(`admin.alerts.severities.${a.severity}`)}
                        </Badge>
                        {a.title}
                        {a.resolved_at && (
                          <Badge tone="success">{t('admin.alerts.resolved')}</Badge>
                        )}
                      </p>
                      <p className="text-muted-foreground whitespace-pre-wrap">{a.message}</p>
                      <p className="text-muted-foreground text-xs">
                        {t('admin.alerts.meta', {
                          time: formatDateTime(a.created_at),
                          by: a.automatic
                            ? t('admin.alerts.automatic')
                            : (a.created_by_name ?? '—'),
                          audience: t(`admin.alerts.audiences.${a.audience}`),
                          count: a.emailed,
                        })}
                      </p>
                    </div>
                    {canAlert && !a.resolved_at && (
                      <Button
                        size="sm"
                        variant="outline"
                        loading={resolveAlert.isPending && resolveAlert.variables === a.id}
                        onClick={() =>
                          resolveAlert.mutate(a.id, {
                            onSuccess: () => toast.success(t('admin.alerts.resolvedToast')),
                          })
                        }
                      >
                        <CheckCheck /> {t('admin.alerts.resolve')}
                      </Button>
                    )}
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
        )}

        {canBilling && (
          <Card>
            <CardHeader>
              <CardTitle>{t('billing.orgKeysTitle')}</CardTitle>
              <CardDescription>{t('billing.keysHint')}</CardDescription>
            </CardHeader>
            <CardContent className="p-0">
              {embedKeys.isLoading ? (
                <Skeleton className="m-5 h-16" />
              ) : !embedKeys.data?.length ? (
                <p className="text-muted-foreground px-6 pb-6 text-sm">{t('billing.orgNoKeys')}</p>
              ) : (
                <EmbedKeysTable rows={embedKeys.data} showOrganization={false} />
              )}
            </CardContent>
          </Card>
        )}

        <ActivityChart
          title={t('charts.orgActivity')}
          caption={t('drill.clickDay')}
          data={data.activity}
          onDayClick={setOrgDay}
        />
        <ProblemsDialog
          day={orgDay}
          scope={{ organizationId: org.id, includeSuccess: true }}
          onClose={() => setOrgDay(null)}
        />

        <div>
          <h2 className="mb-3 font-semibold">{t('admin.recentActivity')}</h2>
          <AuditTable entries={data.recent_activity} />
        </div>
      </div>
      <ConfirmDialog
        open={confirm}
        onOpenChange={setConfirm}
        title={t('admin.suspendTitle')}
        description={t('admin.suspendConfirm', { name: org.name })}
        confirmLabel={t('admin.suspend')}
        loading={action.isPending}
        error={action.error}
        onConfirm={() =>
          action.mutate(`/organizations/${org.id}/suspend`, {
            onSuccess: () => {
              toast.success(t('admin.suspended'))
              setConfirm(false)
            },
          })
        }
      />
    </>
  )
}

function UserActions({ user }: { user: AdminUser }) {
  const { t } = useTranslation()
  const action = useAdminAction()
  if (user.platform_role) return null
  const run = (path: string, message: string) =>
    action.mutate(`/users/${user.id}${path}`, { onSuccess: () => toast.success(message) })
  return (
    <div className="flex justify-end gap-1">
      {user.is_active ? (
        <Button
          variant="ghost"
          size="sm"
          onClick={() => run('/deactivate', t('admin.deactivated'))}
        >
          {t('admin.deactivate')}
        </Button>
      ) : (
        <Button
          variant="ghost"
          size="sm"
          onClick={() => run('/reactivate', t('admin.reactivated_user'))}
        >
          {t('admin.reactivate')}
        </Button>
      )}
      <Button
        variant="ghost"
        size="sm"
        onClick={() => run('/revoke-sessions', t('admin.sessionsRevoked'))}
      >
        {t('admin.revokeSessions')}
      </Button>
    </div>
  )
}

export function AdminUsersPage() {
  const { t } = useTranslation()
  const [search, setSearch] = useState('')
  const [showDeleted, setShowDeleted] = useState(false)
  const { data, isLoading, error } = useAdminUsers(search, showDeleted)
  const canManage = useAdminCan('platform.users.manage')
  return (
    <>
      <PageHeader title={t('admin.users')} />
      <div className="flex flex-wrap items-start gap-4">
        <SearchBox value={search} onChange={setSearch} placeholder={t('admin.searchUsers')} />
        <label className="mt-2 flex items-center gap-2 text-sm">
          <Checkbox checked={showDeleted} onChange={(e) => setShowDeleted(e.target.checked)} />
          {t('history.showDeleted')}
        </label>
      </div>
      <ErrorMessage error={error} className="mb-4" />
      <Card className="overflow-x-auto">
        {isLoading ? (
          <Skeleton className="m-5 h-20" />
        ) : (
          <table className="w-full text-sm">
            <thead className="text-muted-foreground border-b text-xs">
              <tr>
                <th className="px-4 py-2.5 text-start font-medium">{t('auth.email')}</th>
                <th className="px-4 py-2.5 text-start font-medium">{t('admin.orgCount')}</th>
                <th className="px-4 py-2.5 text-start font-medium">{t('admin.status')}</th>
                <th className="px-4 py-2.5 text-start font-medium">{t('admin.lastLogin')}</th>
                {canManage && <th className="px-4 py-2.5" />}
              </tr>
            </thead>
            <tbody className="divide-y">
              {data?.items.map((u) => (
                <tr key={u.id}>
                  <td className="px-4 py-2.5">
                    <Link to={`/admin/users/${u.id}`} className="font-medium hover:underline">
                      {u.full_name}
                    </Link>
                    {u.platform_role && (
                      <Badge tone="primary" className="ms-2">
                        {t(`admin.roles.${u.platform_role}`)}
                      </Badge>
                    )}
                    <span className="text-muted-foreground block text-xs">{u.email}</span>
                  </td>
                  <td className="px-4 py-2.5 tabular-nums">{u.organizations}</td>
                  <td className="px-4 py-2.5">
                    <span className="flex flex-wrap gap-1">
                      {u.deleted_at && <Badge tone="destructive">{t('history.deleted')}</Badge>}
                      <Badge tone={u.is_active ? 'success' : 'destructive'}>
                        {u.is_active ? t('admin.active') : t('admin.inactive')}
                      </Badge>
                      <Badge>
                        {u.email_verified ? t('admin.verified') : t('admin.unverified')}
                      </Badge>
                    </span>
                  </td>
                  <td className="text-muted-foreground px-4 py-2.5 whitespace-nowrap">
                    {u.last_login_at ? formatDateTime(u.last_login_at) : t('admin.never')}
                  </td>
                  {canManage && (
                    <td className="px-4 py-2.5">
                      <UserActions user={u} />
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </>
  )
}

export function AdminAuditPage() {
  const { t } = useTranslation()
  const [status, setStatus] = useState('')
  const [action, setAction] = useState('')
  const [offset, setOffset] = useState(0)
  const { data, isLoading, error } = useAdminAudit({
    status: status || undefined,
    action: action || undefined,
    offset,
  })
  return (
    <>
      <PageHeader title={t('admin.audit')} />
      <div className="mb-4 flex flex-wrap gap-2">
        <NativeSelect
          className="w-44"
          value={status}
          onChange={(e) => {
            setStatus(e.target.value)
            setOffset(0)
          }}
        >
          <option value="">{t('admin.allStatuses')}</option>
          {(['success', 'failure', 'denied'] as const).map((s) => (
            <option key={s} value={s}>
              {t(`audit.statuses.${s}`)}
            </option>
          ))}
        </NativeSelect>
        <Input
          className="max-w-xs"
          value={action}
          placeholder={t('admin.filterAction')}
          onChange={(e) => {
            setAction(e.target.value)
            setOffset(0)
          }}
        />
      </div>
      <ErrorMessage error={error} className="mb-4" />
      <AuditTable entries={data?.items} loading={isLoading} showOrganization />
      {data && data.total > 50 && (
        <div className="mt-4 flex items-center justify-between text-sm">
          <span className="text-muted-foreground">
            {t('audit.range', {
              from: offset + 1,
              to: Math.min(offset + 50, data.total),
              total: data.total,
            })}
          </span>
          <div className="flex gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={offset === 0}
              onClick={() => setOffset(Math.max(0, offset - 50))}
            >
              {t('audit.previous')}
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={offset + 50 >= data.total}
              onClick={() => setOffset(offset + 50)}
            >
              {t('audit.next')}
            </Button>
          </div>
        </div>
      )}
    </>
  )
}

export function AdminSystemPage() {
  const { t } = useTranslation()
  const { data, error } = useAdminSystem()
  const rows: [string, string | number | undefined][] = [
    ['admin.environment', data?.environment],
    ['admin.version', data?.version],
    ['admin.llm', data?.llm_provider],
    ['admin.model', data?.llm_model],
    ['admin.statementTimeout', data ? `${data.customer_statement_timeout_ms} ms` : undefined],
    ['admin.maxPageSize', data?.max_page_size],
  ]
  return (
    <>
      <PageHeader title={t('admin.system')} />
      <ErrorMessage error={error} className="mb-4" />
      <div className="grid gap-6">
        <Services services={data?.services} />
        <CatalogCard />
        <AIModelCard />
        <Card>
          <CardContent className="grid gap-x-8 gap-y-3 sm:grid-cols-2">
            {rows.map(([key, value]) => (
              <div key={key} className="flex justify-between gap-4 border-b py-2 text-sm">
                <span className="text-muted-foreground">{t(key)}</span>
                <span className="font-mono">{value ?? '…'}</span>
              </div>
            ))}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>{t('admin.rateLimits')}</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-3 sm:grid-cols-4">
            {Object.entries(data?.rate_limits ?? {}).map(([key, value]) => (
              <div key={key} className="rounded-lg border p-3">
                <p className="text-muted-foreground font-mono text-xs">{key}</p>
                <p className="text-lg font-semibold tabular-nums">{value}</p>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </>
  )
}
