import { Plus, X } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import { Input, NativeSelect } from '@/components/ui/input'
import type { FieldView, FilterOperator, QueryFilter } from '@/lib/types'

interface Draft {
  field: string
  operator: FilterOperator
  value: string
}

const NO_VALUE: FilterOperator[] = ['is_null', 'not_null']

function toFilter(d: Draft, field: FieldView | undefined): QueryFilter {
  if (NO_VALUE.includes(d.operator)) return { field: d.field, operator: d.operator }
  if (d.operator === 'in')
    return {
      field: d.field,
      operator: 'in',
      value: d.value
        .split(',')
        .map((v) => v.trim())
        .filter(Boolean),
    }
  if (field?.category === 'boolean')
    return { field: d.field, operator: d.operator, value: d.value === 'true' }
  return { field: d.field, operator: d.operator, value: d.value }
}

function toDraft(f: QueryFilter): Draft {
  const value = Array.isArray(f.value)
    ? f.value.join(', ')
    : f.value === undefined || f.value === null
      ? ''
      : String(f.value)
  return { field: f.field, operator: f.operator, value }
}

export function FilterPanel({
  fields,
  filters,
  onApply,
}: {
  fields: FieldView[]
  filters: QueryFilter[]
  onApply: (filters: QueryFilter[]) => void
}) {
  const { t } = useTranslation()
  const filterable = fields.filter((f) => f.filterable)
  const [drafts, setDrafts] = useState<Draft[]>(() => filters.map(toDraft))
  const byName = new Map(filterable.map((f) => [f.name, f]))

  const add = () => {
    const first = filterable[0]
    if (first)
      setDrafts((d) => [
        ...d,
        { field: first.name, operator: first.operators[0] ?? 'eq', value: '' },
      ])
  }
  const set = (i: number, patch: Partial<Draft>) =>
    setDrafts((d) => d.map((x, j) => (j === i ? { ...x, ...patch } : x)))

  return (
    <div className="bg-muted/40 grid gap-3 rounded-lg border p-3">
      {drafts.map((d, i) => {
        const field = byName.get(d.field)
        const inputType =
          field?.category === 'date'
            ? 'date'
            : field && ['integer', 'decimal', 'float'].includes(field.category)
              ? 'number'
              : 'text'
        return (
          <div key={i} className="grid gap-2 sm:grid-cols-[1fr_1fr_1.4fr_auto]">
            <NativeSelect
              aria-label={t('data.field')}
              value={d.field}
              onChange={(e) => {
                const next = byName.get(e.target.value)
                set(i, { field: e.target.value, operator: next?.operators[0] ?? 'eq', value: '' })
              }}
            >
              {filterable.map((f) => (
                <option key={f.name} value={f.name}>
                  {f.label}
                </option>
              ))}
            </NativeSelect>
            <NativeSelect
              aria-label={t('data.operator')}
              value={d.operator}
              onChange={(e) => set(i, { operator: e.target.value as FilterOperator })}
            >
              {(field?.operators ?? []).map((op) => (
                <option key={op} value={op}>
                  {t(`data.operators.${op}`)}
                </option>
              ))}
            </NativeSelect>
            {NO_VALUE.includes(d.operator) ? (
              <span />
            ) : field?.category === 'boolean' ? (
              <NativeSelect
                aria-label={t('data.value')}
                value={d.value || 'true'}
                onChange={(e) => set(i, { value: e.target.value })}
              >
                <option value="true">{t('data.yes')}</option>
                <option value="false">{t('data.no')}</option>
              </NativeSelect>
            ) : (
              <Input
                aria-label={t('data.value')}
                type={d.operator === 'in' ? 'text' : inputType}
                placeholder={d.operator === 'in' ? t('data.inHint') : t('data.value')}
                value={d.value}
                onChange={(e) => set(i, { value: e.target.value })}
              />
            )}
            <Button
              variant="ghost"
              size="icon"
              aria-label={t('common.remove')}
              onClick={() => setDrafts((x) => x.filter((_, j) => j !== i))}
            >
              <X />
            </Button>
          </div>
        )
      })}
      <div className="flex flex-wrap gap-2">
        <Button variant="outline" size="sm" onClick={add} disabled={!filterable.length}>
          <Plus /> {t('data.addFilter')}
        </Button>
        <div className="ms-auto flex gap-2">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              setDrafts([])
              onApply([])
            }}
          >
            {t('data.clear')}
          </Button>
          <Button
            size="sm"
            onClick={() =>
              onApply(
                drafts
                  .filter(
                    (d) =>
                      NO_VALUE.includes(d.operator) ||
                      d.value.trim() !== '' ||
                      byName.get(d.field)?.category === 'boolean',
                  )
                  .map((d) =>
                    toFilter(
                      d.value === '' && byName.get(d.field)?.category === 'boolean'
                        ? { ...d, value: 'true' }
                        : d,
                      byName.get(d.field),
                    ),
                  ),
              )
            }
          >
            {t('data.apply')}
          </Button>
        </div>
      </div>
    </div>
  )
}
