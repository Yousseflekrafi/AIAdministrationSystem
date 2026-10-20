import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CalendarClock, Pause, Play, Send, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { ErrorMessage } from '@/components/ui/error-message'
import { FormField } from '@/components/ui/form-field'
import { Input, NativeSelect } from '@/components/ui/input'
import { Badge, Skeleton } from '@/components/ui/misc'
import { useActiveOrganization, useMembers } from '@/features/organizations/api'
import { api } from '@/lib/api'
import { formatRelative } from '@/lib/format'
import type { OrgRole, QueryFilter, ResourceView } from '@/lib/types'
import { useAuthStore } from '@/stores/auth-store'

const FREQUENCIES = ['daily', 'weekly', 'monthly'] as const
const EXPORTING: OrgRole[] = ['owner', 'admin', 'developer', 'analyst']
type Frequency = (typeof FREQUENCIES)[number]

interface ScheduledReport {
  id: string
  name: string
  format: 'csv' | 'xlsx'
  frequency: Frequency
  hour: number
  weekday: number | null
  day_of_month: number | null
  recipients: { user_id: string; full_name: string | null }[]
  enabled: boolean
  next_run_at: string
  last_run_at: string | null
  last_sent: number | null
  last_error: string | null
  created_by_name: string | null
  mine: boolean
}

/** Weekday names in the current language, Monday first (2024-01-01 was a Monday). */
function weekdayName(day: number, language: string) {
  return new Intl.DateTimeFormat(language, { weekday: 'long', timeZone: 'UTC' }).format(
    new Date(Date.UTC(2024, 0, 1 + day)),
  )
}

/** Email this table (with the current filters) to members on a schedule. */
export function ReportsDialog({
  resource,
  filters,
  sort,
  search,
  open,
  onOpenChange,
}: {
  resource: ResourceView
  filters: QueryFilter[]
  sort: { field: string; direction: 'asc' | 'desc' } | null
  search: string
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const { t, i18n } = useTranslation()
  const queryClient = useQueryClient()
  const me = useAuthStore((s) => s.user?.id)
  const { organization } = useActiveOrganization()
  const members = useMembers(open ? organization?.id : undefined)
  const reports = useQuery({
    queryKey: ['reports', resource.id],
    queryFn: ({ signal }) =>
      api<ScheduledReport[]>(`/resources/${resource.id}/reports`, { signal }),
    enabled: open,
  })
  const [name, setName] = useState('')
  const [format, setFormat] = useState<'csv' | 'xlsx'>('xlsx')
  const [frequency, setFrequency] = useState<Frequency>('weekly')
  const [weekday, setWeekday] = useState(0)
  const [day, setDay] = useState(1)
  const [hour, setHour] = useState(7)
  const [picked, setPicked] = useState<string[] | null>(null)
  const recipients = picked ?? (me ? [me] : [])
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['reports', resource.id] })

  const create = useMutation({
    mutationFn: () =>
      api<ScheduledReport>(`/resources/${resource.id}/reports`, {
        method: 'POST',
        body: {
          name: name.trim(),
          state: { filters, sort, search },
          format,
          frequency,
          hour,
          weekday: frequency === 'weekly' ? weekday : null,
          day_of_month: frequency === 'monthly' ? day : null,
          recipient_ids: recipients,
        },
      }),
    onSuccess: () => {
      toast.success(t('reports.created'))
      setName('')
      void refresh()
    },
  })
  const update = useMutation({
    mutationFn: ({ id, enabled }: { id: string; enabled: boolean }) =>
      api(`/resources/${resource.id}/reports/${id}`, { method: 'PATCH', body: { enabled } }),
    onSuccess: refresh,
  })
  const sendNow = useMutation({
    mutationFn: (id: string) =>
      api<ScheduledReport>(`/resources/${resource.id}/reports/${id}/send`, { method: 'POST' }),
    onSuccess: (report) => {
      const message = t('reports.sent', { count: report.last_sent ?? 0 })
      if (report.last_error) toast.warning(message, { description: report.last_error })
      else toast.success(message)
      void refresh()
    },
  })
  const remove = useMutation({
    mutationFn: (id: string) =>
      api(`/resources/${resource.id}/reports/${id}`, { method: 'DELETE' }),
    onSuccess: refresh,
  })

  const describe = (r: ScheduledReport) => {
    const time = `${String(r.hour).padStart(2, '0')}:00 UTC`
    if (r.frequency === 'weekly')
      return t('reports.everyWeek', { day: weekdayName(r.weekday ?? 0, i18n.language), time })
    if (r.frequency === 'monthly')
      return t('reports.everyMonth', { day: r.day_of_month ?? 1, time })
    return t('reports.everyDay', { time })
  }
  const toggle = (id: string, on: boolean) =>
    setPicked(on ? [...recipients, id] : recipients.filter((r) => r !== id))

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[85vh] max-w-2xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <CalendarClock className="size-4" aria-hidden />{' '}
            {t('reports.title', { resource: resource.label })}
          </DialogTitle>
          <DialogDescription>{t('reports.description')}</DialogDescription>
        </DialogHeader>

        <form
          className="grid gap-3 rounded-lg border p-4"
          onSubmit={(e) => {
            e.preventDefault()
            create.mutate()
          }}
        >
          <ErrorMessage error={create.error} />
          <div className="grid gap-3 sm:grid-cols-[1fr_auto]">
            <FormField label={t('reports.name')}>
              <Input
                value={name}
                onChange={(e) => setName(e.target.value)}
                maxLength={120}
                placeholder={t('reports.namePlaceholder')}
              />
            </FormField>
            <FormField label={t('reports.format')}>
              <NativeSelect
                value={format}
                onChange={(e) => setFormat(e.target.value as typeof format)}
              >
                <option value="xlsx">Excel (.xlsx)</option>
                <option value="csv">CSV</option>
              </NativeSelect>
            </FormField>
          </div>
          <p className="text-muted-foreground text-sm">
            {filters.length || search ? t('reports.usesFilters') : t('reports.allRecords')}
          </p>
          <div className="grid gap-3 sm:grid-cols-3">
            <FormField label={t('reports.frequency')}>
              <NativeSelect
                value={frequency}
                onChange={(e) => setFrequency(e.target.value as Frequency)}
              >
                {FREQUENCIES.map((f) => (
                  <option key={f} value={f}>
                    {t(`reports.frequencies.${f}`)}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            {frequency === 'weekly' && (
              <FormField label={t('reports.weekday')}>
                <NativeSelect value={weekday} onChange={(e) => setWeekday(Number(e.target.value))}>
                  {[0, 1, 2, 3, 4, 5, 6].map((d) => (
                    <option key={d} value={d}>
                      {weekdayName(d, i18n.language)}
                    </option>
                  ))}
                </NativeSelect>
              </FormField>
            )}
            {frequency === 'monthly' && (
              <FormField label={t('reports.dayOfMonth')}>
                <NativeSelect value={day} onChange={(e) => setDay(Number(e.target.value))}>
                  {Array.from({ length: 28 }, (_, i) => i + 1).map((d) => (
                    <option key={d} value={d}>
                      {d}
                    </option>
                  ))}
                </NativeSelect>
              </FormField>
            )}
            <FormField label={t('reports.hour')}>
              <NativeSelect value={hour} onChange={(e) => setHour(Number(e.target.value))}>
                {Array.from({ length: 24 }, (_, h) => h).map((h) => (
                  <option key={h} value={h}>
                    {`${String(h).padStart(2, '0')}:00 UTC`}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
          </div>
          <fieldset className="grid gap-1">
            <legend className="mb-1 text-sm font-medium">{t('reports.recipients')}</legend>
            <p className="text-muted-foreground mb-1 text-xs">{t('reports.recipientsHint')}</p>
            <div className="grid max-h-40 gap-1 overflow-y-auto sm:grid-cols-2">
              {(members.data ?? []).map((m) => {
                const allowed = EXPORTING.includes(m.role)
                return (
                  <label
                    key={m.user_id}
                    className="flex min-w-0 items-center gap-2 text-sm"
                    title={allowed ? m.email : t('reports.cannotExport')}
                  >
                    <Checkbox
                      checked={recipients.includes(m.user_id)}
                      disabled={!allowed}
                      onChange={(e) => toggle(m.user_id, e.target.checked)}
                    />
                    <span className={`truncate ${allowed ? '' : 'text-muted-foreground'}`}>
                      {m.full_name || m.email}
                    </span>
                  </label>
                )
              })}
            </div>
          </fieldset>
          <Button
            type="submit"
            loading={create.isPending}
            disabled={!name.trim() || recipients.length === 0}
            className="justify-self-start"
          >
            <CalendarClock /> {t('reports.create')}
          </Button>
        </form>

        <ErrorMessage error={reports.error ?? update.error ?? sendNow.error ?? remove.error} />
        {reports.isLoading ? (
          <Skeleton className="h-20" />
        ) : !reports.data?.length ? (
          <p className="text-muted-foreground py-4 text-center text-sm">{t('reports.empty')}</p>
        ) : (
          <ul className="divide-y rounded-lg border">
            {reports.data.map((r) => (
              <li key={r.id} className="flex flex-wrap items-start gap-2 p-3 text-sm">
                <div className="min-w-0 flex-1 space-y-0.5">
                  <p className="flex flex-wrap items-center gap-2 font-medium">
                    {r.name}
                    <Badge>{r.format.toUpperCase()}</Badge>
                    {!r.enabled && <Badge>{t('reports.paused')}</Badge>}
                  </p>
                  <p className="text-muted-foreground">
                    {describe(r)} ·{' '}
                    {r.recipients.map((p) => p.full_name ?? t('reports.formerMember')).join(', ')}
                  </p>
                  <p className="text-muted-foreground text-xs">
                    {r.enabled && t('reports.next', { when: formatRelative(r.next_run_at) })}
                    {r.last_run_at &&
                      ` · ${t('reports.last', { when: formatRelative(r.last_run_at), count: r.last_sent ?? 0 })}`}
                    {!r.mine && r.created_by_name && ` · ${r.created_by_name}`}
                  </p>
                  {r.last_error && <p className="text-destructive text-xs">{r.last_error}</p>}
                </div>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={t('reports.sendNow')}
                  title={t('reports.sendNow')}
                  loading={sendNow.isPending && sendNow.variables === r.id}
                  onClick={() => sendNow.mutate(r.id)}
                >
                  <Send />
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={r.enabled ? t('reports.pause') : t('reports.resume')}
                  title={r.enabled ? t('reports.pause') : t('reports.resume')}
                  onClick={() => update.mutate({ id: r.id, enabled: !r.enabled })}
                >
                  {r.enabled ? <Pause /> : <Play />}
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={t('common.remove')}
                  title={t('common.remove')}
                  onClick={() => remove.mutate(r.id)}
                >
                  <Trash2 />
                </Button>
              </li>
            ))}
          </ul>
        )}
      </DialogContent>
    </Dialog>
  )
}
