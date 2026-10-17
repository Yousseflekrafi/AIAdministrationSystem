import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { rankedBars, timeBars, timeLine } from './builders'
import { ChartCard } from './chart-card'
import { DARK, LIGHT } from './tokens'

type AnyRecord = Record<string, unknown>
const ctx = { locale: 'en', rtl: false }

describe('chart builders encode the mark specs', () => {
  it('caps bars at 24px, rounds only the top data-end and shows a legend for 2+ series', () => {
    const option = timeBars(
      LIGHT,
      ['2026-10-01', '2026-10-02'],
      [
        { name: 'Succeeded', values: [3, 4], color: LIGHT.ok },
        { name: 'Failed or denied', values: [1, 0], color: LIGHT.problem },
      ],
      ctx,
    ) as AnyRecord
    const series = option.series as AnyRecord[]
    expect(series.every((s) => s.barMaxWidth === 24 && s.stack === 'total')).toBe(true)
    expect((series[0]?.itemStyle as AnyRecord).borderRadius).toBe(0)
    expect((series[1]?.itemStyle as AnyRecord).borderRadius).toEqual([4, 4, 0, 0])
    expect((series[1]?.itemStyle as AnyRecord).borderColor).toBe(LIGHT.surface) // the 2px surface gap
    expect((option.legend as AnyRecord).show).not.toBe(false)
    expect(((option.yAxis as AnyRecord).splitLine as AnyRecord).lineStyle).toEqual({
      color: LIGHT.grid,
      width: 1,
      type: 'solid',
    })
  })

  it('hides the legend for a single series and draws a 2px line with a 10% wash', () => {
    const option = timeLine(
      DARK,
      ['2026-10-01'],
      { name: 'Sign-ups', values: [2], color: DARK.series[0] },
      ctx,
    ) as AnyRecord
    expect((option.legend as AnyRecord).show).toBe(false)
    const line = (option.series as AnyRecord[])[0] as AnyRecord
    expect((line.lineStyle as AnyRecord).width).toBe(2)
    expect((line.areaStyle as AnyRecord).opacity).toBe(0.1)
  })

  it('mirrors axes in RTL', () => {
    const option = timeBars(LIGHT, ['2026-10-01'], [{ name: 'x', values: [1], color: LIGHT.ok }], {
      locale: 'ar',
      rtl: true,
    }) as AnyRecord
    expect((option.xAxis as AnyRecord).inverse).toBe(true)
    expect((option.yAxis as AnyRecord).position).toBe('right')
    const ranked = rankedBars(LIGHT, [{ label: 'a', value: 1 }], {
      color: LIGHT.series[0],
      rtl: true,
      name: 'n',
    }) as AnyRecord
    expect((ranked.yAxis as AnyRecord).position).toBe('right')
  })

  it('never uses a series color for text', () => {
    const option = rankedBars(LIGHT, [{ label: 'Morocco', value: 3 }], {
      color: LIGHT.series[0],
      rtl: false,
      name: 'n',
    }) as AnyRecord
    const label = ((option.series as AnyRecord[])[0] as AnyRecord).label as AnyRecord
    expect(label.color).toBe(LIGHT.textSecondary)
  })
})

describe('ChartCard', () => {
  it('offers a table view with every value', async () => {
    render(
      <ChartCard
        title="Team by role"
        headline={5}
        table={{
          columns: ['Name', 'Count'],
          rows: [
            ['Owner', 1],
            ['Viewer', 4],
          ],
        }}
      >
        <p>chart</p>
      </ChartCard>,
    )
    expect(screen.getByText('chart')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Show as table' }))
    expect(screen.getByRole('cell', { name: 'Viewer' })).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: '4' })).toBeInTheDocument()
    expect(screen.queryByText('chart')).not.toBeInTheDocument()
  })
})

describe('bar/line switch', () => {
  it('builds lines for the same series and lets the reader switch', async () => {
    const { timeSeries } = await import('./builders')
    const option = timeSeries(
      'line',
      LIGHT,
      ['2026-10-01', '2026-10-02'],
      [
        { name: 'a', values: [1, 2], color: LIGHT.series[0] },
        { name: 'b', values: [2, 1], color: LIGHT.series[1] },
      ],
      { locale: 'en', rtl: false },
    )
    const series = option.series as { type: string }[]
    expect(series.map((s) => s.type)).toEqual(['line', 'line'])
    expect((option.legend as { show?: boolean }).show).not.toBe(false)

    const { render, screen } = await import('@testing-library/react')
    const userEvent = (await import('@testing-library/user-event')).default
    const { ChartCard } = await import('./chart-card')
    const onKindChange = vi.fn()
    render(
      <ChartCard title="Activity" kind="bar" onKindChange={onKindChange}>
        <div />
      </ChartCard>,
    )
    await userEvent.click(screen.getByRole('radio', { name: 'Lines' }))
    expect(onKindChange).toHaveBeenCalledWith('line')
  })
})
