import { useQuery } from '@tanstack/react-query'
import { Gauge, MessageSquare } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { ErrorMessage } from '@/components/ui/error-message'
import { Badge, PageHeader, Skeleton } from '@/components/ui/misc'
import { useActiveOrganization } from '@/features/organizations/api'
import { PLAN_LIMIT_KEYS, usePlan } from '@/features/plans/api'
import { api } from '@/lib/api'
import { formatNumber } from '@/lib/format'
import { cn } from '@/lib/utils'

interface OrgAIUsage {
  month: string
  totals: { questions: number; failed: number; input_tokens: number; output_tokens: number }
  days: { day: string; questions: number }[]
}

function Meter({ label, used, limit }: { label: string; used: number; limit: number | null }) {
  const { t } = useTranslation()
  const pct = limit ? Math.min(100, Math.round((used / limit) * 100)) : 0
  const tone = !limit
    ? 'bg-primary'
    : pct >= 100
      ? 'bg-destructive'
      : pct >= 80
        ? 'bg-warning'
        : 'bg-primary'
  return (
    <div className="space-y-1.5">
      <div className="flex items-baseline justify-between gap-2 text-sm">
        <span className="font-medium">{label}</span>
        <span className="text-muted-foreground tabular-nums">
          {limit === null
            ? t('plan.unlimitedUsed', { used: formatNumber(used) })
            : t('plan.used', { used: formatNumber(used), limit: formatNumber(limit) })}
        </span>
      </div>
      <div className="bg-muted h-2 overflow-hidden rounded-full" aria-hidden>
        <div
          className={cn('h-full rounded-full', tone)}
          style={{ width: `${limit ? Math.max(2, pct) : 100}%`, opacity: limit ? 1 : 0.25 }}
        />
      </div>
    </div>
  )
}

/** The company's plan, what it may still add, and its AI usage this month. */
export function PlanPage() {
  const { t } = useTranslation()
  const { organization } = useActiveOrganization()
  const { data, isLoading, error } = usePlan(organization?.id)
  const canSeeAI = organization?.permissions.includes('org.update') ?? false
  const ai = useQuery({
    queryKey: ['organizations', organization?.id, 'ai-usage'],
    queryFn: ({ signal }) =>
      api<OrgAIUsage>(`/organizations/${organization?.id ?? ''}/ai-usage`, { signal }),
    enabled: Boolean(organization?.id) && canSeeAI,
  })
  const max = Math.max(1, ...(ai.data?.days.map((d) => d.questions) ?? [1]))

  return (
    <>
      <PageHeader
        title={t('plan.title')}
        description={t('plan.description')}
        actions={
          <Button asChild>
            <Link to="/app/messages">
              <MessageSquare /> {t('plan.upgrade')}
            </Link>
          </Button>
        }
      />
      <ErrorMessage error={error} className="mb-4" />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader className="flex flex-row flex-wrap items-center gap-3">
            <div className="min-w-0 flex-1">
              <CardTitle className="flex items-center gap-2">
                <Gauge className="size-4" aria-hidden /> {t('plan.current')}
                {data && <Badge tone="primary">{t(`plan.names.${data.plan}`)}</Badge>}
              </CardTitle>
              <CardDescription>
                {data && !data.enforced ? t('plan.notEnforced') : t('plan.limitsHint')}
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent className="grid gap-4">
            {isLoading || !data ? (
              <Skeleton className="h-48" />
            ) : (
              PLAN_LIMIT_KEYS.map((key) => (
                <Meter
                  key={key}
                  label={t(`plan.limits.${key}`)}
                  used={data.usage[key]}
                  limit={data.limits[key]}
                />
              ))
            )}
          </CardContent>
        </Card>
        {canSeeAI && (
          <Card>
            <CardHeader>
              <CardTitle>{t('plan.aiTitle')}</CardTitle>
              <CardDescription>{t('plan.aiHint')}</CardDescription>
            </CardHeader>
            <CardContent className="grid gap-4">
              <ErrorMessage error={ai.error} />
              {!ai.data ? (
                <Skeleton className="h-40" />
              ) : (
                <>
                  <dl className="grid grid-cols-3 gap-3 text-sm">
                    {[
                      ['questions', ai.data.totals.questions],
                      ['failed', ai.data.totals.failed],
                      ['tokens', ai.data.totals.input_tokens + ai.data.totals.output_tokens],
                    ].map(([k, v]) => (
                      <div key={k} className="rounded-lg border p-3">
                        <dt className="text-muted-foreground text-xs">{t(`plan.ai.${k}`)}</dt>
                        <dd className="text-lg font-semibold tabular-nums">
                          {formatNumber(Number(v))}
                        </dd>
                      </div>
                    ))}
                  </dl>
                  {ai.data.days.length === 0 ? (
                    <p className="text-muted-foreground text-sm">{t('plan.aiEmpty')}</p>
                  ) : (
                    <div
                      className="flex h-32 items-end gap-1"
                      role="img"
                      aria-label={t('plan.aiChart')}
                    >
                      {ai.data.days.map((d) => (
                        <div
                          key={d.day}
                          className="bg-primary/80 hover:bg-primary min-w-1 flex-1 rounded-t"
                          style={{ height: `${Math.max(4, (d.questions / max) * 100)}%` }}
                          title={`${d.day}: ${d.questions}`}
                        />
                      ))}
                    </div>
                  )}
                </>
              )}
            </CardContent>
          </Card>
        )}
      </div>
    </>
  )
}
