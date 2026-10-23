import { useCallback, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { timeBars } from '@/components/charts/builders'
import { EChart } from '@/components/charts/echart'
import type { ChartTokens } from '@/components/charts/tokens'
import { useChartContext } from '@/components/charts/use-chart-context'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { formatNumber } from '@/lib/format'

export interface AIDay {
  day: string
  questions: number
  failed: number
  input_tokens?: number
  output_tokens?: number
  cost_usd?: number
}

/** Every day of the month (``YYYY-MM``), with zero for days without questions. */
function fillMonth(month: string, days: AIDay[]): AIDay[] {
  const [year = 1970, m = 1] = month.split('-').map(Number)
  const count = new Date(Date.UTC(year, m, 0)).getUTCDate()
  const byDay = new Map(days.map((d) => [d.day, d]))
  return Array.from({ length: count }, (_, i) => {
    const day = `${month}-${String(i + 1).padStart(2, '0')}`
    return byDay.get(day) ?? { day, questions: 0, failed: 0 }
  })
}

/** Questions per day this month (answered and failed, stacked): hover for the numbers,
 *  click a day for its details. */
export function AIUsageChart({ month, days }: { month: string; days: AIDay[] }) {
  const { t, i18n } = useTranslation()
  const ctx = useChartContext()
  const all = fillMonth(month, days)
  const [open, setOpen] = useState<AIDay | null>(null)
  const build = useCallback(
    (tk: ChartTokens) =>
      timeBars(
        tk,
        all.map((d) => d.day),
        [
          {
            name: t('plan.ai.answered'),
            values: all.map((d) => d.questions - d.failed),
            color: tk.ok,
          },
          { name: t('plan.ai.failed'), values: all.map((d) => d.failed), color: tk.problem },
        ],
        ctx,
      ),
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `all` is derived from these
    [month, days, t, ctx],
  )
  const dayLabel = (iso: string) =>
    new Intl.DateTimeFormat(i18n.language, {
      weekday: 'long',
      day: 'numeric',
      month: 'long',
      timeZone: 'UTC',
    }).format(new Date(`${iso}T00:00:00Z`))

  const rows: [string, string][] = open
    ? [
        [t('plan.ai.questions'), formatNumber(open.questions)],
        [t('plan.ai.answered'), formatNumber(open.questions - open.failed)],
        [t('plan.ai.failed'), formatNumber(open.failed)],
        [t('plan.ai.inputTokens'), formatNumber(open.input_tokens ?? 0)],
        [t('plan.ai.outputTokens'), formatNumber(open.output_tokens ?? 0)],
        [
          t('plan.ai.cost'),
          `$${formatNumber(open.cost_usd ?? 0, { minimumFractionDigits: 2, maximumFractionDigits: 4 })}`,
        ],
      ]
    : []

  return (
    <figure className="grid gap-1">
      <figcaption className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="text-sm font-medium">{t('plan.aiChart')}</span>
        <span className="text-muted-foreground text-xs">{t('plan.aiChartHint')}</span>
      </figcaption>
      <EChart
        build={build}
        height={180}
        label={t('plan.aiChartSummary', {
          count: all.reduce((n, d) => n + d.questions, 0),
          days: all.filter((d) => d.questions > 0).length,
        })}
        onPointClick={(i) => all[i] && setOpen(all[i])}
      />
      <Dialog open={open !== null} onOpenChange={(o) => !o && setOpen(null)}>
        <DialogContent className="max-w-sm">
          <DialogHeader>
            <DialogTitle>{open ? dayLabel(open.day) : ''}</DialogTitle>
            <DialogDescription>{t('plan.aiDayDescription')}</DialogDescription>
          </DialogHeader>
          {open && open.questions === 0 ? (
            <p className="text-muted-foreground text-sm">{t('plan.aiDayEmpty')}</p>
          ) : (
            <dl className="divide-y rounded-lg border text-sm">
              {rows.map(([k, v]) => (
                <div key={k} className="flex justify-between gap-4 px-3 py-2">
                  <dt className="text-muted-foreground">{k}</dt>
                  <dd className="font-medium tabular-nums">{v}</dd>
                </div>
              ))}
            </dl>
          )}
        </DialogContent>
      </Dialog>
    </figure>
  )
}
