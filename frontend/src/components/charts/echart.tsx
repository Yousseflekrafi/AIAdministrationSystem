import { BarChart, LineChart } from 'echarts/charts'
import { AriaComponent, GridComponent, LegendComponent, TooltipComponent } from 'echarts/components'
import * as echarts from 'echarts/core'
import { SVGRenderer } from 'echarts/renderers'
import { useEffect, useRef } from 'react'

import { cn } from '@/lib/utils'

import type { ChartTokens } from './tokens'
import { useChartTokens } from './use-chart-tokens'

echarts.use([
  BarChart,
  LineChart,
  GridComponent,
  TooltipComponent,
  LegendComponent,
  AriaComponent,
  SVGRenderer,
])

export type ChartOption = echarts.EChartsCoreOption

/**
 * A themed ECharts instance. `build` receives the current tokens, so switching
 * light/dark re-renders with the dark steps (selected, not inverted).
 */
export function EChart({
  build,
  height = 240,
  label,
  className,
  dimmed = false,
}: {
  build: (tokens: ChartTokens) => ChartOption
  height?: number
  label: string
  className?: string
  /** Hold the previous render at reduced opacity while refetching. */
  dimmed?: boolean
}) {
  const ref = useRef<HTMLDivElement>(null)
  const chart = useRef<echarts.ECharts | null>(null)
  const tokens = useChartTokens()

  useEffect(() => {
    const el = ref.current
    if (!el) return
    const instance = echarts.init(el, undefined, { renderer: 'svg' })
    chart.current = instance
    const observer = new ResizeObserver(() => instance.resize())
    observer.observe(el)
    return () => {
      observer.disconnect()
      instance.dispose()
      chart.current = null
    }
  }, [])

  useEffect(() => {
    chart.current?.setOption(
      {
        aria: { enabled: true, label: { description: label } },
        animationDuration: 400,
        ...build(tokens),
      },
      { notMerge: true },
    )
  }, [build, tokens, label])

  return (
    <div
      ref={ref}
      role="img"
      aria-label={label}
      style={{ height }}
      className={cn('w-full transition-opacity', dimmed && 'opacity-60', className)}
    />
  )
}
