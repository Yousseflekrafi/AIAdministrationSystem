import { useTranslation } from 'react-i18next'

/** Reads an array (of strings or objects) from the locale files. */
export function useList<T>(key: string): T[] {
  const { t } = useTranslation()
  const value: unknown = t(key, { returnObjects: true })
  return Array.isArray(value) ? (value as T[]) : []
}
