import type { FieldView, ResourceView } from '@/lib/types'

export const TIME = new Set(['date', 'datetime'])
export const CATEGORY = new Set(['text', 'boolean', 'integer', 'uuid', 'other'])

/** Fields the role may chart: filterable (so never hidden or masked) and groupable. */
export function chartableFields(resource: ResourceView): FieldView[] {
  return resource.fields.filter(
    (f) => f.filterable && (TIME.has(f.category) || CATEGORY.has(f.category)),
  )
}

const PREFERRED = /^(status|state|plan|country|category|type|kind|level|role|currency|method)$/i

/** The most useful field to group by: a known categorical, then a date, never the key. */
export function defaultGroupField(fields: FieldView[], pk: string | null): string | null {
  const categorical = fields.filter((f) => CATEGORY.has(f.category) && f.name !== pk)
  return (
    categorical.find((f) => PREFERRED.test(f.name))?.name ??
    fields.find((f) => TIME.has(f.category))?.name ??
    categorical.find((f) => !f.name.endsWith('_id'))?.name ??
    categorical[0]?.name ??
    null
  )
}
