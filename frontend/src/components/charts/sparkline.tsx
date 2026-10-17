import { useId, useState } from 'react'

import { formatDate } from '@/lib/format'

import { useChartTokens } from './use-chart-tokens'

/**
 * Stat-tile sparkline: earlier days in the de-emphasis hue, the current week in the
 * accent, a 2px line with a 10% wash and an end marker. Each day has a hover target
 * wider than the mark, and the label carries every value for screen readers.
 */
export function Sparkline({
  points,
  label,
  currentDays = 7,
  width = 120,
  height = 32,
}: {
  points: { date: string; count: number }[]
  label: string
  currentDays?: number
  width?: number
  height?: number
}) {
  const tokens = useChartTokens()
  const gradient = useId()
  const [hover, setHover] = useState<number | null>(null)
  if (points.length < 2) return null
  const max = Math.max(1, ...points.map((p) => p.count))
  const pad = 3
  const step = (width - pad * 2) / (points.length - 1)
  const x = (i: number) => pad + i * step
  const y = (v: number) => height - pad - (v / max) * (height - pad * 2)
  const line = (from: number, to: number) =>
    points
      .slice(from, to + 1)
      .map((p, j) => `${j === 0 ? 'M' : 'L'}${x(from + j).toFixed(1)},${y(p.count).toFixed(1)}`)
      .join(' ')
  const split = Math.max(0, points.length - currentDays)
  const last = points.length - 1
  const area = `${line(0, last)} L${x(last)},${height - pad} L${x(0)},${height - pad} Z`
  const description = `${label}: ${points.map((p) => `${formatDate(p.date)} ${p.count}`).join(', ')}`
  const hovered = hover === null ? null : points[hover]

  return (
    <div className="relative inline-block" style={{ width, height }}>
      <svg
        width={width}
        height={height}
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label={description}
        className="overflow-visible"
      >
        <defs>
          <linearGradient id={gradient} x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor={tokens.series[0]} stopOpacity="0.14" />
            <stop offset="100%" stopColor={tokens.series[0]} stopOpacity="0" />
          </linearGradient>
        </defs>
        <path d={area} fill={`url(#${gradient})`} />
        <path
          d={line(0, split)}
          fill="none"
          stroke={tokens.neutral}
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <path
          d={line(split, last)}
          fill="none"
          stroke={tokens.series[0]}
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <circle
          cx={x(last)}
          cy={y(points[last]?.count ?? 0)}
          r="3"
          fill={tokens.series[0]}
          stroke={tokens.surface}
          strokeWidth="1.5"
        />
        {hover !== null && (
          <line
            x1={x(hover)}
            x2={x(hover)}
            y1={pad}
            y2={height - pad}
            stroke={tokens.axis}
            strokeWidth="1"
          />
        )}
        {points.map((p, i) => (
          <rect
            key={p.date}
            x={x(i) - step / 2}
            y={0}
            width={step}
            height={height}
            fill="transparent"
            onMouseEnter={() => setHover(i)}
            onMouseLeave={() => setHover(null)}
          />
        ))}
      </svg>
      {hovered && (
        <span className="bg-popover text-popover-foreground pointer-events-none absolute start-1/2 -top-8 z-10 -translate-x-1/2 rounded-md border px-2 py-0.5 text-[11px] whitespace-nowrap shadow-sm rtl:translate-x-1/2">
          {formatDate(hovered.date, { month: 'short', day: 'numeric' })} ·{' '}
          <span className="font-medium tabular-nums">{hovered.count.toLocaleString()}</span>
        </span>
      )}
    </div>
  )
}
