import type { QueryFilter } from '@/lib/types'

/** Filters selecting one UTC day on a date/datetime field. */
export function dayFilters(field: string, day: string): QueryFilter[] {
  const next = new Date(`${day}T00:00:00Z`)
  next.setUTCDate(next.getUTCDate() + 1)
  return [
    { field, operator: 'gte', value: day },
    { field, operator: 'lt', value: next.toISOString().slice(0, 10) },
  ]
}

/** Filters selecting one chart bucket: a category value, or a day/week/month range. */
export function bucketFilters(
  field: string,
  key: string | number | boolean | null,
  time: boolean,
  bucket: 'day' | 'week' | 'month' = 'day',
): QueryFilter[] {
  if (key === null) return [{ field, operator: 'is_null' }]
  if (!time) return [{ field, operator: 'eq', value: key }]
  const start = new Date(String(key))
  const end = new Date(start)
  if (bucket === 'month') end.setUTCMonth(end.getUTCMonth() + 1)
  else end.setUTCDate(end.getUTCDate() + (bucket === 'week' ? 7 : 1))
  return [
    { field, operator: 'gte', value: start.toISOString().slice(0, 10) },
    { field, operator: 'lt', value: end.toISOString().slice(0, 10) },
  ]
}
