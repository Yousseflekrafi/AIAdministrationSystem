/**
 * Chart color tokens. Values come from the validated reference palette
 * (dataviz skill): every combination used below was run through the palette
 * validator in both modes.
 *
 * - `series` 1-3 (blue, orange, aqua): validated all-pairs, light and dark.
 *   Light aqua is below 3:1 contrast, so charts always carry a legend and a
 *   table view (the "relief rule").
 * - `ok` / `problem` (blue <-> red): the activity pair. Green vs red was
 *   rejected: it fails the colorblind check (deutan ΔE 4.1).
 */
export interface ChartTokens {
  mode: 'light' | 'dark'
  surface: string
  text: string
  textSecondary: string
  muted: string
  grid: string
  axis: string
  series: [string, string, string]
  ok: string
  problem: string
  neutral: string
}

export const LIGHT: ChartTokens = {
  mode: 'light',
  surface: '#fcfcfb',
  text: '#0b0b0b',
  textSecondary: '#52514e',
  muted: '#898781',
  grid: '#e1e0d9',
  axis: '#c3c2b7',
  series: ['#2a78d6', '#eb6834', '#1baf7a'],
  ok: '#2a78d6',
  problem: '#d03b3b',
  neutral: '#b5b4ad',
}

export const DARK: ChartTokens = {
  mode: 'dark',
  surface: '#1a1a19',
  text: '#f0efec',
  textSecondary: '#c3c2b7',
  muted: '#898781',
  grid: '#2c2c2a',
  axis: '#383835',
  series: ['#3987e5', '#d95926', '#199e70'],
  ok: '#3987e5',
  problem: '#d03b3b',
  neutral: '#5f5e59',
}
