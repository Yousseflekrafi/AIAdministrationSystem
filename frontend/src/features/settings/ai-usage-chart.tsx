import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { formatNumber } from '@/lib/format'

export interface AIDay {
  day: string
  questions: number
  failed: number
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

const LABELED = new Set([1, 5, 10, 15, 20, 25])

/** Questions per day this month: answered and failed, stacked, with a hover readout. */
export function AIUsageChart({ month, days }: { month: string; days: AIDay[] }) {
  const { t, i18n } = useTranslation()
  const [hover, setHover] = useState<AIDay | null>(null)
  const all = fillMonth(month, days)
  const max = Math.max(1, ...all.map((d) => d.questions))
  const today = new Date().toISOString().slice(0, 10)
  const dayLabel = (iso: string) =>
    new Intl.DateTimeFormat(i18n.language, {
      day: 'numeric',
      month: 'short',
      timeZone: 'UTC',
    }).format(new Date(`${iso}T00:00:00Z`))
  const shown = hover ?? all.find((d) => d.day === today) ?? null

  return (
    <figure className="grid gap-2">
      <figcaption className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs">
        <span className="text-foreground text-sm font-medium">{t('plan.aiChart')}</span>
        <span className="text-muted-foreground flex items-center gap-1.5">
          <span className="bg-primary size-2.5 rounded-sm" aria-hidden /> {t('plan.ai.answered')}
        </span>
        <span className="text-muted-foreground flex items-center gap-1.5">
          <span className="bg-destructive size-2.5 rounded-sm" aria-hidden /> {t('plan.ai.failed')}
        </span>
        <span className="text-muted-foreground ms-auto tabular-nums" aria-live="polite">
          {shown &&
            t('plan.aiDay', {
              day: dayLabel(shown.day),
              count: shown.questions,
              failed: shown.failed,
            })}
        </span>
      </figcaption>
      <div className="relative ps-7">
        <span className="text-muted-foreground absolute start-0 top-0 text-[10px] tabular-nums">
          {formatNumber(max)}
        </span>
        <span className="text-muted-foreground absolute start-0 bottom-0 text-[10px]">0</span>
        <div
          className="border-border flex h-28 items-end gap-0.5 border-b border-dashed"
          role="img"
          aria-label={t('plan.aiChartSummary', {
            count: all.reduce((n, d) => n + d.questions, 0),
            days: all.filter((d) => d.questions > 0).length,
          })}
          onMouseLeave={() => setHover(null)}
        >
          {all.map((d) => {
            const answered = d.questions - d.failed
            return (
              <div
                key={d.day}
                className="flex h-full min-w-0 flex-1 cursor-default flex-col justify-end"
                onMouseEnter={() => setHover(d)}
                title={t('plan.aiDay', {
                  day: dayLabel(d.day),
                  count: d.questions,
                  failed: d.failed,
                })}
              >
                {d.failed > 0 && (
                  <div
                    className="bg-destructive/80 mx-auto w-full max-w-4 rounded-t"
                    style={{ height: `${(d.failed / max) * 100}%` }}
                  />
                )}
                {answered > 0 && (
                  <div
                    className={`bg-primary mx-auto w-full max-w-4 ${d.failed > 0 ? 'mt-0.5' : 'rounded-t'}`}
                    style={{ height: `${(answered / max) * 100}%` }}
                  />
                )}
                {hover?.day === d.day && d.questions === 0 && (
                  <div className="bg-muted mx-auto h-1 w-full max-w-4 rounded-t" />
                )}
              </div>
            )
          })}
        </div>
        <div className="text-muted-foreground mt-1 flex gap-0.5 text-[10px] tabular-nums">
          {all.map((d, i) => (
            <span key={d.day} className="min-w-0 flex-1 text-center">
              {LABELED.has(i + 1) || i === all.length - 1 ? i + 1 : ''}
            </span>
          ))}
        </div>
      </div>
    </figure>
  )
}
