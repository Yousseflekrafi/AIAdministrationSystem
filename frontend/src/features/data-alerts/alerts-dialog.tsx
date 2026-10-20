import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { BellRing, Pause, Play, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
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
import { api } from '@/lib/api'
import { formatNumber, formatRelative } from '@/lib/format'
import type { QueryFilter, ResourceView } from '@/lib/types'

const COMPARISONS = ['gt', 'gte', 'lt', 'lte', 'eq'] as const
const INTERVALS = [15, 60, 360, 1440] as const
const SYMBOL: Record<string, string> = { gt: '>', gte: '≥', lt: '<', lte: '≤', eq: '=' }

interface DataAlert {
  id: string
  name: string
  filters: QueryFilter[]
  comparison: (typeof COMPARISONS)[number]
  threshold: number
  check_every_minutes: number
  enabled: boolean
  triggered: boolean
  last_value: number | null
  last_checked_at: string | null
  last_triggered_at: string | null
  last_error: string | null
  created_by_name: string | null
  mine: boolean
}

const showValue = (value: QueryFilter['value']) =>
  Array.isArray(value)
    ? value.join(', ')
    : value === null || value === undefined
      ? ''
      : String(value)

function useAlerts(resourceId: string, enabled: boolean) {
  return useQuery({
    queryKey: ['alerts', resourceId],
    queryFn: ({ signal }) => api<DataAlert[]>(`/resources/${resourceId}/alerts`, { signal }),
    enabled,
  })
}

/** "Email me when…": alerts on this table, using the filters currently applied. */
export function AlertsDialog({
  resource,
  filters,
  open,
  onOpenChange,
}: {
  resource: ResourceView
  filters: QueryFilter[]
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const { data, isLoading, error } = useAlerts(resource.id, open)
  const [name, setName] = useState('')
  const [comparison, setComparison] = useState<(typeof COMPARISONS)[number]>('gt')
  const [threshold, setThreshold] = useState('0')
  const [interval, setInterval] = useState<number>(60)
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['alerts', resource.id] })
  const create = useMutation({
    mutationFn: () =>
      api<DataAlert>(`/resources/${resource.id}/alerts`, {
        method: 'POST',
        body: {
          name: name.trim(),
          filters,
          comparison,
          threshold: Number(threshold),
          check_every_minutes: interval,
        },
      }),
    onSuccess: () => {
      toast.success(t('dataAlerts.created'))
      setName('')
      void refresh()
    },
  })
  const update = useMutation({
    mutationFn: ({ id, enabled }: { id: string; enabled: boolean }) =>
      api(`/resources/${resource.id}/alerts/${id}`, { method: 'PATCH', body: { enabled } }),
    onSuccess: refresh,
  })
  const remove = useMutation({
    mutationFn: (id: string) => api(`/resources/${resource.id}/alerts/${id}`, { method: 'DELETE' }),
    onSuccess: refresh,
  })
  const label = (field: string) => resource.fields.find((f) => f.name === field)?.label ?? field
  const describe = (fs: QueryFilter[]) =>
    fs.length === 0
      ? t('dataAlerts.allRecords')
      : fs
          .map((f) =>
            `${label(f.field)} ${t(`data.operators.${f.operator}`)} ${showValue(f.value)}`.trim(),
          )
          .join(' · ')

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[85vh] max-w-2xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <BellRing className="size-4" aria-hidden />{' '}
            {t('dataAlerts.title', { resource: resource.label })}
          </DialogTitle>
          <DialogDescription>{t('dataAlerts.description')}</DialogDescription>
        </DialogHeader>

        <form
          className="grid gap-3 rounded-lg border p-4"
          onSubmit={(e) => {
            e.preventDefault()
            create.mutate()
          }}
        >
          <ErrorMessage error={create.error} />
          <FormField label={t('dataAlerts.name')}>
            <Input
              value={name}
              onChange={(e) => setName(e.target.value)}
              maxLength={120}
              placeholder={t('dataAlerts.namePlaceholder')}
            />
          </FormField>
          <p className="text-muted-foreground text-sm">
            <span className="text-foreground font-medium">{t('dataAlerts.records')}</span>{' '}
            {describe(filters)}
          </p>
          <div className="grid gap-3 sm:grid-cols-3">
            <FormField label={t('dataAlerts.when')}>
              <NativeSelect
                value={comparison}
                onChange={(e) => setComparison(e.target.value as typeof comparison)}
              >
                {COMPARISONS.map((c) => (
                  <option key={c} value={c}>
                    {t(`dataAlerts.comparisons.${c}`)}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField label={t('dataAlerts.threshold')}>
              <Input
                type="number"
                min={0}
                value={threshold}
                onChange={(e) => setThreshold(e.target.value)}
              />
            </FormField>
            <FormField label={t('dataAlerts.every')}>
              <NativeSelect value={interval} onChange={(e) => setInterval(Number(e.target.value))}>
                {INTERVALS.map((m) => (
                  <option key={m} value={m}>
                    {t(`dataAlerts.intervals.${m}`)}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
          </div>
          <Button
            type="submit"
            loading={create.isPending}
            disabled={!name.trim() || threshold === '' || Number(threshold) < 0}
            className="justify-self-start"
          >
            <BellRing /> {t('dataAlerts.create')}
          </Button>
        </form>

        <ErrorMessage error={error ?? update.error ?? remove.error} />
        {isLoading ? (
          <Skeleton className="h-20" />
        ) : !data?.length ? (
          <p className="text-muted-foreground py-4 text-center text-sm">{t('dataAlerts.empty')}</p>
        ) : (
          <ul className="divide-y rounded-lg border">
            {data.map((a) => (
              <li key={a.id} className="flex flex-wrap items-start gap-3 p-3 text-sm">
                <div className="min-w-0 flex-1 space-y-0.5">
                  <p className="flex flex-wrap items-center gap-2 font-medium">
                    {a.name}
                    {!a.enabled ? (
                      <Badge>{t('dataAlerts.paused')}</Badge>
                    ) : a.triggered ? (
                      <Badge tone="warning">{t('dataAlerts.triggeredNow')}</Badge>
                    ) : (
                      <Badge tone="success">{t('dataAlerts.watching')}</Badge>
                    )}
                  </p>
                  <p className="text-muted-foreground">
                    {describe(a.filters)} · {SYMBOL[a.comparison]} {formatNumber(a.threshold)} ·{' '}
                    {t(`dataAlerts.intervals.${a.check_every_minutes}`)}
                  </p>
                  <p className="text-muted-foreground text-xs">
                    {a.last_value !== null &&
                      t('dataAlerts.lastValue', { value: formatNumber(a.last_value) })}
                    {a.last_checked_at &&
                      ` · ${t('dataAlerts.checked', { when: formatRelative(a.last_checked_at) })}`}
                    {!a.mine && a.created_by_name && ` · ${a.created_by_name}`}
                  </p>
                  {a.last_error && <p className="text-destructive text-xs">{a.last_error}</p>}
                </div>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={a.enabled ? t('dataAlerts.pause') : t('dataAlerts.resume')}
                  title={a.enabled ? t('dataAlerts.pause') : t('dataAlerts.resume')}
                  onClick={() => update.mutate({ id: a.id, enabled: !a.enabled })}
                >
                  {a.enabled ? <Pause /> : <Play />}
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={t('common.remove')}
                  title={t('common.remove')}
                  onClick={() => remove.mutate(a.id)}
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
