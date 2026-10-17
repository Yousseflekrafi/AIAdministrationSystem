import type { Operation } from '@/lib/types'

export type AccessLevel = 'full' | 'read_write' | 'read_only'

export function accessLevelOf(operations: Operation[]): AccessLevel {
  if (operations.includes('DELETE')) return 'full'
  if (operations.includes('POST') || operations.includes('PUT')) return 'read_write'
  return 'read_only'
}
