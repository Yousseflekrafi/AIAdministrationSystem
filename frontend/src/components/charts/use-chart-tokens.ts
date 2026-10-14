import { useSyncExternalStore } from 'react'

import { type ChartTokens, DARK, LIGHT } from './tokens'

function subscribe(onChange: () => void): () => void {
  const observer = new MutationObserver(onChange)
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] })
  return () => observer.disconnect()
}

const isDark = () => document.documentElement.classList.contains('dark')

/** Light or dark chart tokens, following the app's theme class (not an automatic flip). */
export function useChartTokens(): ChartTokens {
  const dark = useSyncExternalStore(subscribe, isDark, () => false)
  return dark ? DARK : LIGHT
}
