/**
 * Option builders that encode the mark specs once: bars <= 24px with a 4px
 * rounded data-end, 2px lines, area wash at 10%, hairline solid grid, recessive
 * axes, legend for >= 2 series, crosshair tooltip on time series, per-bar
 * tooltip on categories. Text always uses text tokens, never series colors.
 */
import type { ChartOption } from './echart'
import type { ChartTokens } from './tokens'

export interface SeriesSpec {
  name: string
  values: number[]
  color: string
}

const compact = new Intl.NumberFormat(undefined, { notation: 'compact', maximumFractionDigits: 1 })
export const formatCompact = (n: number) => compact.format(n)

export type Granularity = 'day' | 'week' | 'month'

function shortDate(iso: string, locale: string, granularity: Granularity = 'day'): string {
  const d = new Date(iso.length === 10 ? `${iso}T00:00:00Z` : iso)
  const opts: Intl.DateTimeFormatOptions =
    granularity === 'month'
      ? { month: 'short', year: '2-digit' }
      : { month: 'short', day: 'numeric' }
  return new Intl.DateTimeFormat(locale, { ...opts, timeZone: 'UTC' }).format(d)
}

function base(t: ChartTokens, legend: boolean, rtl: boolean): ChartOption {
  return {
    textStyle: {
      fontFamily: 'Inter Variable, ui-sans-serif, system-ui, sans-serif',
      color: t.textSecondary,
    },
    grid: { left: 8, right: 16, top: legend ? 36 : 12, bottom: 8, containLabel: true },
    legend: legend
      ? {
          top: 0,
          [rtl ? 'right' : 'left']: 0,
          icon: 'roundRect',
          itemWidth: 10,
          itemHeight: 10,
          itemGap: 16,
          textStyle: { color: t.textSecondary, fontSize: 12 },
        }
      : { show: false },
    tooltip: {
      backgroundColor: t.surface,
      borderColor: t.grid,
      borderWidth: 1,
      padding: [8, 10],
      textStyle: { color: t.text, fontSize: 12 },
      extraCssText: 'box-shadow: 0 4px 16px rgba(0,0,0,0.12); border-radius: 8px;',
      valueFormatter: (v: unknown) => (typeof v === 'number' ? v.toLocaleString() : '0'),
    },
  }
}

function valueAxis(t: ChartTokens) {
  return {
    type: 'value',
    minInterval: 1,
    axisLabel: { color: t.muted, fontSize: 11, formatter: (v: number) => formatCompact(v) },
    splitLine: { lineStyle: { color: t.grid, width: 1, type: 'solid' } },
    axisLine: { show: false },
    axisTick: { show: false },
  }
}

function categoryAxis(t: ChartTokens, data: string[], extra: Record<string, unknown> = {}) {
  return {
    type: 'category',
    data,
    axisLabel: { color: t.muted, fontSize: 11, hideOverlap: true },
    axisLine: { lineStyle: { color: t.axis, width: 1 } },
    axisTick: { show: false },
    ...extra,
  }
}

/** Stacked (or single) columns over calendar days. */
export function timeBars(
  t: ChartTokens,
  dates: string[],
  series: SeriesSpec[],
  {
    locale,
    rtl,
    stacked = true,
    granularity = 'day',
  }: { locale: string; rtl: boolean; stacked?: boolean; granularity?: Granularity },
): ChartOption {
  return {
    ...base(t, series.length > 1, rtl),
    tooltip: {
      ...(base(t, false, rtl).tooltip as object),
      trigger: 'axis',
      axisPointer: { type: 'line', lineStyle: { color: t.axis, width: 1 } },
    },
    xAxis: categoryAxis(
      t,
      dates.map((d) => shortDate(d, locale, granularity)),
      { inverse: rtl },
    ),
    yAxis: { ...valueAxis(t), position: rtl ? 'right' : 'left' },
    series: series.map((s, i) => ({
      type: 'bar',
      name: s.name,
      // Zero days draw nothing (a 0-height rounded bar would leave a blob on the axis).
      data: s.values.map((v) => (v === 0 ? null : v)),
      stack: stacked ? 'total' : undefined,
      barMaxWidth: 24,
      itemStyle: {
        color: s.color,
        // Round only the data-end of the top segment; the surface border makes the 2px gap.
        borderRadius: !stacked || i === series.length - 1 ? [4, 4, 0, 0] : 0,
        borderColor: t.surface,
        borderWidth: stacked && series.length > 1 ? 1 : 0,
      },
      emphasis: { focus: 'series' },
    })),
  }
}

/** One series as a 2px line with a 10% area wash and an end marker. */
export function timeLine(
  t: ChartTokens,
  dates: string[],
  s: SeriesSpec,
  { locale, rtl, granularity = 'day' }: { locale: string; rtl: boolean; granularity?: Granularity },
): ChartOption {
  const last = s.values.length - 1
  return {
    ...base(t, false, rtl),
    tooltip: {
      ...(base(t, false, rtl).tooltip as object),
      trigger: 'axis',
      axisPointer: { type: 'line', lineStyle: { color: t.axis, width: 1 } },
    },
    xAxis: categoryAxis(
      t,
      dates.map((d) => shortDate(d, locale, granularity)),
      { boundaryGap: false, inverse: rtl },
    ),
    yAxis: { ...valueAxis(t), position: rtl ? 'right' : 'left' },
    series: [
      {
        type: 'line',
        name: s.name,
        data: s.values.map((v, i) =>
          i === last
            ? {
                value: v,
                symbol: 'circle',
                symbolSize: 9,
                itemStyle: { color: s.color, borderColor: t.surface, borderWidth: 2 },
              }
            : v,
        ),
        showSymbol: false,
        symbol: 'circle',
        symbolSize: 8,
        lineStyle: { width: 2, color: s.color, cap: 'round', join: 'round' },
        itemStyle: { color: s.color },
        areaStyle: { color: s.color, opacity: 0.1 },
        smooth: false,
      },
    ],
  }
}

/** Horizontal bars for ranked categories: one hue (or per-bar meaning colors), value at the tip. */
export function rankedBars(
  t: ChartTokens,
  items: { label: string; value: number; color?: string }[],
  { color, rtl, name }: { color: string; rtl: boolean; name: string },
): ChartOption {
  const ordered = [...items].reverse() // ECharts draws category axes bottom-up
  return {
    ...base(t, false, rtl),
    grid: { left: 8, right: 40, top: 4, bottom: 4, containLabel: true },
    tooltip: { ...(base(t, false, rtl).tooltip as object), trigger: 'item' },
    xAxis: { ...valueAxis(t), show: false, inverse: rtl },
    yAxis: categoryAxis(
      t,
      ordered.map((i) => i.label),
      {
        position: rtl ? 'right' : 'left',
        axisLabel: { color: t.textSecondary, fontSize: 12, width: 140, overflow: 'truncate' },
        axisLine: { show: false },
      },
    ),
    series: [
      {
        type: 'bar',
        name,
        data: ordered.map((i) => ({ value: i.value, itemStyle: { color: i.color ?? color } })),
        barMaxWidth: 16,
        itemStyle: { borderRadius: rtl ? [4, 0, 0, 4] : [0, 4, 4, 0] },
        label: {
          show: true,
          position: rtl ? 'left' : 'right',
          color: t.textSecondary,
          fontSize: 11,
          formatter: (p: { value: number }) =>
            p.value >= 100_000 ? formatCompact(p.value) : p.value.toLocaleString(),
        },
      },
    ],
  }
}

/**
 * Several series as 2px lines over the same days (one axis, never stacked: a line
 * reads as its own value). One series falls back to `timeLine` with its area wash.
 * Hover shows >=8px markers; a legend is present for >= 2 series.
 */
export function timeLines(
  t: ChartTokens,
  dates: string[],
  series: SeriesSpec[],
  opts: { locale: string; rtl: boolean; granularity?: Granularity },
): ChartOption {
  const [first] = series
  if (series.length === 1 && first) return timeLine(t, dates, first, opts)
  return {
    ...base(t, true, opts.rtl),
    tooltip: {
      ...(base(t, false, opts.rtl).tooltip as object),
      trigger: 'axis',
      axisPointer: { type: 'line', lineStyle: { color: t.axis, width: 1 } },
    },
    xAxis: categoryAxis(
      t,
      dates.map((d) => shortDate(d, opts.locale, opts.granularity)),
      { boundaryGap: false, inverse: opts.rtl },
    ),
    yAxis: { ...valueAxis(t), position: opts.rtl ? 'right' : 'left' },
    series: series.map((s) => ({
      type: 'line',
      name: s.name,
      data: s.values,
      showSymbol: false,
      symbol: 'circle',
      symbolSize: 8,
      lineStyle: { width: 2, color: s.color, cap: 'round', join: 'round' },
      itemStyle: { color: s.color, borderColor: t.surface, borderWidth: 2 },
      emphasis: { focus: 'series' },
    })),
  }
}

export type ChartKind = 'bar' | 'line'

/** The same daily data as columns or lines - the reader picks the form. */
export function timeSeries(
  kind: ChartKind,
  t: ChartTokens,
  dates: string[],
  series: SeriesSpec[],
  opts: { locale: string; rtl: boolean; stacked?: boolean; granularity?: Granularity },
): ChartOption {
  return kind === 'line' ? timeLines(t, dates, series, opts) : timeBars(t, dates, series, opts)
}
