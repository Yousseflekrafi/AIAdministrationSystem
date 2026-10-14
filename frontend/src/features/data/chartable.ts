import type { FieldView, ResourceView } from '@/lib/types'

export const TIME = new Set(['date', 'datetime'])
export const CATEGORY = new Set(['text', 'boolean', 'integer', 'uuid', 'other'])

/** Fields the role may chart: filterable (so never hidden or masked) and groupable. */
export function chartableFields(resource: ResourceView): FieldView[] {
  return resource.fields.filter(
    (f) => f.filterable && (TIME.has(f.category) || CATEGORY.has(f.category)),
  )
}
