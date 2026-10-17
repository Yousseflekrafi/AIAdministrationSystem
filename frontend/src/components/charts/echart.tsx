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
  onPointClick,
  pointAxis = 'x',
}: {
  build: (tokens: ChartTokens) => ChartOption
  height?: number
  label: string
  className?: string
  /** Hold the previous render at reduced opacity while refetching. */
  dimmed?: boolean
  /** Index of the clicked category (bar, point, or anywhere in that day's column). */
  onPointClick?: (index: number) => void
  /** Which axis holds the categories: 'y' for horizontal (ranked) bars. */
  pointAxis?: 'x' | 'y'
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

  const clickRef = useRef(onPointClick)
  useEffect(() => {
    clickRef.current = onPointClick
  }, [onPointClick])

  const clickable = Boolean(onPointClick)
  useEffect(() => {
    const instance = chart.current
    if (!instance || !clickable) return
    // A click anywhere in a day's column counts, not only on the 2px line. Use the day
    // the crosshair/tooltip is showing, so the click opens exactly what the reader sees.
    let hovered: number | null = null
    const onPointer = (event: unknown) => {
      const info = (event as { axesInfo?: { value: number }[] }).axesInfo?.[0]
      hovered = info ? Math.round(info.value) : null
    }
    instance.on('updateAxisPointer', onPointer)
    const zr = instance.getZr()
    const handler = (event: { offsetX: number; offsetY: number }) => {
      const point = [event.offsetX, event.offsetY]
      if (!instance.containPixel('grid', point)) return
      const coords = instance.convertFromPixel('grid', point)
      const index = coords[pointAxis === 'y' ? 1 : 0]
      const target = hovered ?? (typeof index === 'number' ? Math.round(index) : null)
      if (target !== null && target >= 0) clickRef.current?.(target)
    }
    zr.on('click', handler)
    zr.setCursorStyle('pointer')
    return () => {
      zr.off('click', handler)
      instance.off('updateAxisPointer', onPointer)
    }
  }, [clickable, pointAxis])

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
      // ECharts mirrors RTL charts itself (inverse axes, label sides); an inherited
      // dir="rtl" would flip the SVG text anchors a second time and hide labels.
      dir="ltr"
      style={{ height }}
      className={cn('w-full transition-opacity', dimmed && 'opacity-60', className)}
    />
  )
}
