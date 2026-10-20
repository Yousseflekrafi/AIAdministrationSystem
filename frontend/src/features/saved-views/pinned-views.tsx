import { Pin } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { formatNumber } from '@/lib/format'

import { usePinnedViews } from './api'

/** Views pinned to the Overview, with a live count (read with this person's access). */
export function PinnedViews({ organizationId }: { organizationId: string }) {
  const { t } = useTranslation()
  const { data } = usePinnedViews(organizationId)
  if (!data?.length) return null
  return (
    <Card className="mb-4">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Pin className="size-4" aria-hidden /> {t('views.pinnedTitle')}
        </CardTitle>
      </CardHeader>
      <CardContent className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {data.map((v) => (
          <Link
            key={v.id}
            to={`/app/data/${v.resource_id}?view=${v.id}`}
            className="hover:bg-accent/40 rounded-lg border p-3 transition-colors"
            title={v.unavailable ?? undefined}
          >
            <p className="text-muted-foreground truncate text-xs">{v.resource_label}</p>
            <p className="truncate text-sm font-medium">{v.name}</p>
            <p className="mt-1 text-2xl font-semibold tabular-nums">
              {v.count === null ? '—' : formatNumber(v.count)}
            </p>
            {v.unavailable && (
              <p className="text-muted-foreground line-clamp-2 text-xs">{t('views.unavailable')}</p>
            )}
          </Link>
        ))}
      </CardContent>
    </Card>
  )
}
