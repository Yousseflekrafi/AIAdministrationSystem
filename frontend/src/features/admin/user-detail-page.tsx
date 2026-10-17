import { useMutation, useQuery, useQueryClient, keepPreviousData } from '@tanstack/react-query'
import { ArrowLeft, Download } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Checkbox } from '@/components/ui/checkbox'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { ErrorMessage } from '@/components/ui/error-message'
import { Input, NativeSelect } from '@/components/ui/input'
import { Badge, PageHeader, Skeleton } from '@/components/ui/misc'
import { ActivityChart } from '@/features/analytics/charts'
import { api, apiDownload, saveBlob } from '@/lib/api'
import { formatDate, formatDateTime } from '@/lib/format'
import type { AuditLogEntry, OrgRole, Page, PlatformRole } from '@/lib/types'

import { useAdminCan } from './api'
import { ProblemsDialog } from './problems-dialog'

interface UserDetail {
  id: string
  email: string
  full_name: string
  email_verified: boolean
  is_active: boolean
  deleted_at: string | null
  platform_role: PlatformRole | null
  created_at: string
  last_login_at: string | null
  active_sessions: number
  memberships: {
    organization_id: string
    organization_name: string
    role: OrgRole
    joined_at: string
  }[]
  activity: { date: string; succeeded: number; problems: number }[]
}

interface Filters {
  date_from: string
  date_to: string
  status: string
  action: string
}

const EMPTY: Filters = { date_from: '', date_to: '', status: '', action: '' }
const PAGE = 50
const STATUS_TONE = { success: 'success', failure: 'destructive', denied: 'warning' } as const

/** datetime-local value (local time) -> ISO string with timezone. */
const toIso = (local: string) => (local ? new Date(local).toISOString() : undefined)

export function AdminUserDetailPage() {
  const { t } = useTranslation()
  const { userId = '' } = useParams()
  const queryClient = useQueryClient()
  const canManage = useAdminCan('platform.users.manage')
  const [draft, setDraft] = useState<Filters>(EMPTY)
  const [filters, setFilters] = useState<Filters>(EMPTY)
  const [offset, setOffset] = useState(0)
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [format, setFormat] = useState<'xlsx' | 'csv'>('xlsx')
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [drillDay, setDrillDay] = useState<string | null>(null)

  const detail = useQuery({
    queryKey: ['admin', 'user', userId],
    queryFn: ({ signal }) => api<UserDetail>(`/admin/users/${userId}`, { signal }),
  })
  const query = {
    date_from: toIso(filters.date_from),
    date_to: toIso(filters.date_to),
    status: filters.status || undefined,
    action: filters.action || undefined,
  }
  const history = useQuery({
    queryKey: ['admin', 'user', userId, 'history', query, offset],
    queryFn: ({ signal }) =>
      api<Page<AuditLogEntry>>(`/admin/users/${userId}/history`, {
        query: { ...query, limit: PAGE, offset },
        signal,
      }),
    placeholderData: keepPreviousData,
  })
  const exportFile = useMutation({
    mutationFn: (ids: string[] | null) =>
      apiDownload(`/admin/users/${userId}/history/export`, {
        format,
        ...query,
        ...(ids ? { ids } : {}),
      }),
    onSuccess: ({ blob, filename }) => {
      saveBlob(blob, filename)
      toast.success(t('history.exported'))
    },
  })
  const lifecycle = useMutation({
    mutationFn: (action: 'delete' | 'restore') =>
      api<undefined>(`/admin/users/${userId}/${action}`, { method: 'POST' }),
    onSuccess: async (_d, action) => {
      toast.success(action === 'delete' ? t('history.deletedToast') : t('history.restoredToast'))
      setConfirmDelete(false)
      await queryClient.invalidateQueries({ queryKey: ['admin'] })
    },
  })

  const items = history.data?.items ?? []
  const allOnPage = items.length > 0 && items.every((i) => selected.has(i.id))
  const toggle = (id: string, on: boolean) =>
    setSelected((prev) => {
      const next = new Set(prev)
      if (on) next.add(id)
      else next.delete(id)
      return next
    })

  if (detail.isLoading) return <Skeleton className="h-64" />
  if (detail.error || !detail.data) return <ErrorMessage error={detail.error} />
  const user = detail.data

  return (
    <>
      <Link
        to="/admin/users"
        className="text-muted-foreground hover:text-foreground mb-3 inline-flex items-center gap-1 text-sm"
      >
        <ArrowLeft className="size-4 rtl:rotate-180" /> {t('history.back')}
      </Link>
      <PageHeader
        title={user.full_name}
        description={user.email}
        actions={
          <>
            {user.platform_role && (
              <Badge tone="primary">{t(`admin.roles.${user.platform_role}`)}</Badge>
            )}
            {user.deleted_at ? (
              <Badge tone="destructive">{t('history.deleted')}</Badge>
            ) : (
              <Badge tone={user.is_active ? 'success' : 'warning'}>
                {user.is_active ? t('admin.active') : t('admin.inactive')}
              </Badge>
            )}
            {canManage &&
              !user.platform_role &&
              (user.deleted_at ? (
                <Button
                  variant="outline"
                  loading={lifecycle.isPending}
                  onClick={() => lifecycle.mutate('restore')}
                >
                  {t('history.restore')}
                </Button>
              ) : (
                <Button variant="destructive" onClick={() => setConfirmDelete(true)}>
                  {t('history.delete')}
                </Button>
              ))}
          </>
        }
      />
      <ErrorMessage error={lifecycle.error} className="mb-4" />

      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle className="text-sm font-medium">{t('history.details')}</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-2 text-sm">
            <Row label={t('history.created')} value={formatDate(user.created_at)} />
            <Row
              label={t('admin.lastLogin')}
              value={user.last_login_at ? formatDateTime(user.last_login_at) : t('admin.never')}
            />
            <Row label={t('history.sessions')} value={String(user.active_sessions)} />
            <Row
              label={t('admin.verified')}
              value={user.email_verified ? t('data.yes') : t('data.no')}
            />
            <p className="text-muted-foreground mt-3 text-xs font-medium">
              {t('history.memberships')}
            </p>
            {user.memberships.length === 0 && (
              <p className="text-muted-foreground text-sm">{t('history.noMemberships')}</p>
            )}
            {user.memberships.map((m) => (
              <div key={m.organization_id} className="flex items-center justify-between gap-2">
                <Link
                  className="truncate hover:underline"
                  to={`/admin/organizations/${m.organization_id}`}
                >
                  {m.organization_name}
                </Link>
                <Badge>{t(`roles.${m.role}`)}</Badge>
              </div>
            ))}
          </CardContent>
        </Card>
        <ActivityChart
          className="lg:col-span-2"
          title={t('history.activity')}
          caption={t('drill.clickDay')}
          data={user.activity}
          onDayClick={setDrillDay}
        />
        <ProblemsDialog
          day={drillDay}
          scope={{ userId, includeSuccess: true }}
          onClose={() => setDrillDay(null)}
        />
      </div>

      <h2 className="mt-8 mb-3 font-semibold">{t('history.title')}</h2>
      <Card className="mb-3">
        <CardContent className="grid gap-3 sm:grid-cols-2 lg:grid-cols-[1fr_1fr_10rem_1fr_auto]">
          <label className="grid gap-1 text-xs font-medium">
            {t('history.from')}
            <Input
              type="datetime-local"
              value={draft.date_from}
              onChange={(e) => setDraft({ ...draft, date_from: e.target.value })}
            />
          </label>
          <label className="grid gap-1 text-xs font-medium">
            {t('history.to')}
            <Input
              type="datetime-local"
              value={draft.date_to}
              onChange={(e) => setDraft({ ...draft, date_to: e.target.value })}
            />
          </label>
          <label className="grid gap-1 text-xs font-medium">
            {t('history.status')}
            <NativeSelect
              value={draft.status}
              onChange={(e) => setDraft({ ...draft, status: e.target.value })}
            >
              <option value="">{t('admin.allStatuses')}</option>
              {(['success', 'failure', 'denied'] as const).map((s) => (
                <option key={s} value={s}>
                  {t(`audit.statuses.${s}`)}
                </option>
              ))}
            </NativeSelect>
          </label>
          <label className="grid gap-1 text-xs font-medium">
            {t('history.action')}
            <Input
              value={draft.action}
              placeholder={t('admin.filterAction')}
              onChange={(e) => setDraft({ ...draft, action: e.target.value })}
            />
          </label>
          <div className="flex items-end gap-2">
            <Button
              onClick={() => {
                setFilters(draft)
                setOffset(0)
                setSelected(new Set())
              }}
            >
              {t('history.apply')}
            </Button>
            <Button
              variant="ghost"
              onClick={() => {
                setDraft(EMPTY)
                setFilters(EMPTY)
                setOffset(0)
                setSelected(new Set())
              }}
            >
              {t('history.reset')}
            </Button>
          </div>
        </CardContent>
      </Card>

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <span className="text-muted-foreground text-sm">
          {t('history.events', { count: history.data?.total ?? 0 })}
        </span>
        <div className="ms-auto flex flex-wrap items-center gap-2">
          <NativeSelect
            aria-label={t('history.format')}
            className="h-8 w-36 text-xs"
            value={format}
            onChange={(e) => setFormat(e.target.value as 'xlsx' | 'csv')}
          >
            <option value="xlsx">{t('history.excel')}</option>
            <option value="csv">{t('history.csv')}</option>
          </NativeSelect>
          <Button
            variant="outline"
            size="sm"
            disabled={selected.size === 0}
            loading={exportFile.isPending && exportFile.variables !== null}
            onClick={() => exportFile.mutate([...selected])}
          >
            <Download /> {t('history.exportSelected', { count: selected.size })}
          </Button>
          <Button
            size="sm"
            disabled={!history.data?.total}
            loading={exportFile.isPending && exportFile.variables === null}
            onClick={() => exportFile.mutate(null)}
          >
            <Download /> {t('history.exportAll', { count: history.data?.total ?? 0 })}
          </Button>
        </div>
      </div>
      <ErrorMessage error={history.error ?? exportFile.error} className="mb-3" />

      <Card className={`overflow-x-auto ${history.isFetching ? 'opacity-70' : ''}`}>
        <table className="w-full text-sm">
          <thead className="text-muted-foreground border-b text-xs">
            <tr>
              <th className="w-10 px-4 py-2.5">
                <Checkbox
                  aria-label={t('history.selectAll')}
                  checked={allOnPage}
                  onChange={(e) => items.forEach((i) => toggle(i.id, e.target.checked))}
                />
              </th>
              <th className="px-4 py-2.5 text-start font-medium">{t('audit.time')}</th>
              <th className="px-4 py-2.5 text-start font-medium">{t('audit.action')}</th>
              <th className="px-4 py-2.5 text-start font-medium">{t('audit.status')}</th>
              <th className="px-4 py-2.5 text-start font-medium">{t('audit.target')}</th>
              <th className="px-4 py-2.5 text-start font-medium">{t('audit.ip')}</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {items.map((e) => (
              <tr key={e.id} className={selected.has(e.id) ? 'bg-accent/50' : undefined}>
                <td className="px-4 py-2.5">
                  <Checkbox
                    aria-label={e.action}
                    checked={selected.has(e.id)}
                    onChange={(ev) => toggle(e.id, ev.target.checked)}
                  />
                </td>
                <td className="text-muted-foreground px-4 py-2.5 whitespace-nowrap">
                  {formatDateTime(e.created_at)}
                </td>
                <td className="px-4 py-2.5 font-mono text-xs">{e.action}</td>
                <td className="px-4 py-2.5">
                  <Badge tone={STATUS_TONE[e.status]}>{t(`audit.statuses.${e.status}`)}</Badge>
                </td>
                <td className="text-muted-foreground px-4 py-2.5 text-xs">
                  {typeof e.details.resource === 'string'
                    ? e.details.resource
                    : (e.resource_type ?? '—')}
                </td>
                <td className="text-muted-foreground px-4 py-2.5 font-mono text-xs">
                  {e.ip_address ?? '—'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      {history.data && history.data.total > PAGE && (
        <div className="mt-3 flex items-center justify-between text-sm">
          <span className="text-muted-foreground">
            {t('audit.range', {
              from: offset + 1,
              to: Math.min(offset + PAGE, history.data.total),
              total: history.data.total,
            })}
          </span>
          <div className="flex gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={offset === 0}
              onClick={() => setOffset(Math.max(0, offset - PAGE))}
            >
              {t('audit.previous')}
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={offset + PAGE >= history.data.total}
              onClick={() => setOffset(offset + PAGE)}
            >
              {t('audit.next')}
            </Button>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={confirmDelete}
        onOpenChange={setConfirmDelete}
        title={t('history.deleteTitle')}
        description={t('history.deleteConfirm', { email: user.email })}
        confirmLabel={t('history.delete')}
        loading={lifecycle.isPending}
        error={lifecycle.error}
        onConfirm={() => lifecycle.mutate('delete')}
      />
    </>
  )
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between gap-3">
      <span className="text-muted-foreground">{label}</span>
      <span className="text-end">{value}</span>
    </div>
  )
}
