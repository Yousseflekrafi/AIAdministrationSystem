import { useMemo } from 'react'

import { type ResourceOverview, useDataOverview } from '@/features/data/overview-api'
import { useActiveOrganization } from '@/features/organizations/api'
import { sumPoints } from '@/lib/series'

export interface ProjectStats {
  resources: number
  records: number
  attention: number
  errors: number
  points: { date: string; count: number }[]
  last: ResourceOverview['last_activity']
}

/** Live numbers per project, folded from the resource overview (same permissions). */
export function useProjectStats(): Map<string, ProjectStats> {
  const { organization } = useActiveOrganization()
  const { data = [] } = useDataOverview(organization?.id)
  return useMemo(() => {
    const byProject = new Map<string, ResourceOverview[]>()
    for (const card of data)
      byProject.set(card.project_id, [...(byProject.get(card.project_id) ?? []), card])
    const result = new Map<string, ProjectStats>()
    for (const [id, cards] of byProject) {
      const last = cards
        .map((c) => c.last_activity)
        .filter((a): a is NonNullable<typeof a> => Boolean(a))
        .sort((a, b) => b.at.localeCompare(a.at))[0]
      result.set(id, {
        resources: cards.length,
        records: cards.reduce((n, c) => n + (c.record_count ?? 0), 0),
        attention: cards.reduce(
          (n, c) => n + (c.status?.items.reduce((m, s) => m + s.count, 0) ?? 0),
          0,
        ),
        errors: cards.filter((c) => c.error).length,
        points: sumPoints(cards.filter((c) => c.trend).map((c) => c.trend?.points ?? [])),
        last: last ?? null,
      })
    }
    return result
  }, [data])
}
