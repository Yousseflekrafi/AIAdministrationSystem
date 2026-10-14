import { Lock } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { formatDate, formatDateTime } from '@/lib/format'
import type { CellValue, FieldView } from '@/lib/types'

function text(value: CellValue): string {
  return typeof value === 'object' ? JSON.stringify(value) : String(value)
}

export function Cell({ field, value }: { field: FieldView; value: CellValue }) {
  const { t } = useTranslation()
  if (value === null) return <span className="text-muted-foreground">—</span>
  if (field.masked) {
    return (
      <span
        className="text-muted-foreground inline-flex items-center gap-1"
        title={t('data.masked')}
      >
        <Lock className="size-3" aria-label={t('data.masked')} />
        {text(value)}
      </span>
    )
  }
  switch (field.category) {
    case 'boolean':
      return <span>{value ? t('data.yes') : t('data.no')}</span>
    case 'datetime':
      return (
        <span className="whitespace-nowrap">
          {typeof value === 'string' ? formatDateTime(value) : text(value)}
        </span>
      )
    case 'date':
      return (
        <span className="whitespace-nowrap">
          {typeof value === 'string' ? formatDate(value) : text(value)}
        </span>
      )
    case 'integer':
    case 'decimal':
    case 'float':
      return <span className="tabular-nums">{text(value)}</span>
    case 'json':
      return <span className="font-mono text-xs">{JSON.stringify(value).slice(0, 80)}</span>
    default:
      return <span className="block max-w-xs truncate">{text(value)}</span>
  }
}
