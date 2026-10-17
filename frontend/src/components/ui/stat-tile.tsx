import { ArrowDownRight, ArrowUpRight, Minus } from 'lucide-react'
import type { ReactNode } from 'react'

import { Sparkline } from '@/components/charts/sparkline'
import { formatNumber } from '@/lib/format'

import { Card, CardContent } from './card'
import { Skeleton } from './misc'

/**
 * Stat tile: label, value, optional delta vs a named period and a sparkline. The delta
 * is text ink with an arrow — whether "up" is good depends on the metric, so no color
 * judgement is made for generic counts.
 */
export function StatTile({
  label,
  value,
  delta,
  deltaLabel,
  points,
  icon,
  footer,
}: {
  label: string
  value: number | string | undefined
  delta?: number | null
  deltaLabel?: string
  points?: { date: string; count: number }[]
  icon?: ReactNode
  footer?: ReactNode
}) {
  const Arrow =
    delta === null || delta === undefined || delta === 0
      ? Minus
      : delta > 0
        ? ArrowUpRight
        : ArrowDownRight
  return (
    <Card>
      <CardContent className="flex h-full flex-col gap-2">
        <p className="text-muted-foreground flex items-center gap-1.5 text-sm [&_svg]:size-4">
          {icon}
          {label}
        </p>
        {value === undefined ? (
          <Skeleton className="h-8 w-20" />
        ) : (
          <div className="flex items-end justify-between gap-3">
            <p className="text-2xl font-semibold tracking-tight">
              {typeof value === 'number' ? formatNumber(value) : value}
            </p>
            {points && points.length > 1 && (
              <Sparkline points={points} label={label} width={96} height={28} />
            )}
          </div>
        )}
        {(delta !== undefined || footer) && (
          <p className="text-muted-foreground mt-auto flex items-center gap-1 text-xs">
            {delta !== undefined && (
              <>
                <Arrow className="size-3.5" aria-hidden />
                <span className="tabular-nums">
                  {delta === null
                    ? '—'
                    : `${delta > 0 ? '+' : ''}${formatNumber(delta, { maximumFractionDigits: 1 })}%`}
                </span>
                {deltaLabel && <span>{deltaLabel}</span>}
              </>
            )}
            {footer}
          </p>
        )}
      </CardContent>
    </Card>
  )
}
