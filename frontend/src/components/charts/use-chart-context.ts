import { useMemo } from 'react'
import { useTranslation } from 'react-i18next'

/** Locale and direction for chart axes (RTL mirrors the time axis and labels). */
export function useChartContext(): { locale: string; rtl: boolean } {
  const { i18n } = useTranslation()
  const locale = i18n.resolvedLanguage ?? 'en'
  const rtl = i18n.dir(locale) === 'rtl'
  return useMemo(() => ({ locale, rtl }), [locale, rtl])
}
