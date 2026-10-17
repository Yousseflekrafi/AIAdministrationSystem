import { usePersistentState } from '@/lib/use-persistent-state'

import type { ChartKind } from './builders'

const KINDS = ['bar', 'line'] as const

/** Bar/line preference per chart, remembered for this viewer. */
export function useChartKind(id: string, initial: ChartKind = 'bar') {
  return usePersistentState<ChartKind>(`aap-chart-kind-${id}`, initial, KINDS)
}
