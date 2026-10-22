import { Check, ClipboardCheck, Undo2, X } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { ErrorMessage } from '@/components/ui/error-message'
import { Input } from '@/components/ui/input'
import { Badge, PageHeader, Skeleton } from '@/components/ui/misc'
import { formatRelative } from '@/lib/format'

import { type ChangeRequest, useChangeRequests, useDecide } from './api'

const show = (value: unknown): string =>
  value === null || value === undefined
    ? '—'
    : typeof value === 'string'
      ? value
      : JSON.stringify(value)

const TONE = { approved: 'success', rejected: 'destructive', cancelled: 'neutral' } as const

function ChangeCard({ change }: { change: ChangeRequest }) {
  const { t } = useTranslation()
  const decide = useDecide()
  const [note, setNote] = useState('')
  const fields = Object.keys(change.values)
  const run = (action: 'approve' | 'reject' | 'cancel') =>
    decide.mutate(
      { id: change.id, action, note },
      { onSuccess: () => toast.success(t(`approvals.done.${action}`)) },
    )

  return (
    <Card>
      <CardContent className="space-y-3 pt-5">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="primary">{t(`approvals.ops.${change.operation}`)}</Badge>
          <Link
            to={`/app/data/${change.resource_id}`}
            className="font-medium underline-offset-2 hover:underline"
          >
            {change.resource_label}
          </Link>
          {change.record_ids.length > 0 && (
            <span className="text-muted-foreground text-sm">
              {t('approvals.records', { ids: change.record_ids.join(', ') })}
            </span>
          )}
          {change.status !== 'pending' && (
            <Badge tone={TONE[change.status]}>{t(`approvals.status.${change.status}`)}</Badge>
          )}
          <span className="text-muted-foreground ms-auto text-xs">
            {change.mine ? t('approvals.you') : change.requested_by_name} ·{' '}
            {formatRelative(change.created_at)}
          </span>
        </div>
        {fields.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-muted-foreground text-start text-xs">
                <tr>
                  <th className="py-1 text-start font-medium">{t('approvals.field')}</th>
                  {change.before && (
                    <th className="py-1 text-start font-medium">{t('approvals.before')}</th>
                  )}
                  <th className="py-1 text-start font-medium">{t('approvals.after')}</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {fields.map((f) => (
                  <tr key={f}>
                    <td className="py-1 pe-3">{change.field_labels[f] ?? f}</td>
                    {change.before && (
                      <td className="text-muted-foreground py-1 pe-3 line-through">
                        {show(change.before[f])}
                      </td>
                    )}
                    <td className="py-1 font-medium">{show(change.values[f])}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {change.status !== 'pending' && (
          <p className="text-muted-foreground text-xs">
            {change.decided_by_name &&
              t('approvals.decidedBy', {
                name: change.decided_by_name,
                when: change.decided_at ? formatRelative(change.decided_at) : '',
              })}
            {change.note && ` · “${change.note}”`}
          </p>
        )}
        <ErrorMessage error={decide.error} />
        {change.status === 'pending' &&
          (change.mine ? (
            <Button variant="outline" size="sm" onClick={() => run('cancel')}>
              <Undo2 /> {t('approvals.cancel')}
            </Button>
          ) : (
            <div className="flex flex-wrap items-center gap-2">
              <Input
                value={note}
                onChange={(e) => setNote(e.target.value)}
                maxLength={500}
                placeholder={t('approvals.notePlaceholder')}
                aria-label={t('approvals.note')}
                className="min-w-0 flex-1 sm:max-w-sm"
              />
              <Button size="sm" loading={decide.isPending} onClick={() => run('approve')}>
                <Check /> {t('approvals.approve')}
              </Button>
              <Button variant="outline" size="sm" onClick={() => run('reject')}>
                <X /> {t('approvals.reject')}
              </Button>
            </div>
          ))}
      </CardContent>
    </Card>
  )
}

export function ApprovalsPage() {
  const { t } = useTranslation()
  const [tab, setTab] = useState<'pending' | 'decided'>('pending')
  const { data, isLoading, error } = useChangeRequests(tab)
  return (
    <>
      <PageHeader title={t('approvals.title')} description={t('approvals.description')} />
      <div className="mb-4 flex gap-2" role="tablist">
        {(['pending', 'decided'] as const).map((key) => (
          <Button
            key={key}
            role="tab"
            aria-selected={tab === key}
            variant={tab === key ? 'secondary' : 'ghost'}
            size="sm"
            onClick={() => setTab(key)}
          >
            {t(`approvals.tabs.${key}`)}
          </Button>
        ))}
      </div>
      <ErrorMessage error={error} className="mb-4" />
      {isLoading ? (
        <Skeleton className="h-32" />
      ) : !data?.length ? (
        <Card>
          <CardContent className="text-muted-foreground flex flex-col items-center gap-2 py-10 text-sm">
            <ClipboardCheck className="size-6" aria-hidden />
            {tab === 'pending' ? t('approvals.emptyPending') : t('approvals.emptyDecided')}
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-4">
          {data.map((c) => (
            <ChangeCard key={c.id} change={c} />
          ))}
        </div>
      )}
    </>
  )
}
