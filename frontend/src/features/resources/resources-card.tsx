import { ArrowRight, Plus, Settings2, Table2 } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { ErrorMessage } from '@/components/ui/error-message'
import { Badge, Skeleton } from '@/components/ui/misc'
import type { Operation } from '@/lib/types'

import { useResources } from './api'

export function OperationBadges({ operations }: { operations: Operation[] }) {
  const { t } = useTranslation()
  return (
    <span className="flex flex-wrap gap-1">
      {operations.map((op) => (
        <Badge
          key={op}
          tone={op === 'DELETE' ? 'destructive' : op === 'GET' ? 'neutral' : 'primary'}
        >
          {t(`resources.ops.${op}`)}
        </Badge>
      ))}
    </span>
  )
}

export function ResourcesCard({
  projectId,
  canConfigure,
}: {
  projectId: string
  canConfigure: boolean
}) {
  const { t } = useTranslation()
  const { data: resources, isLoading, error } = useResources(projectId)
  return (
    <Card>
      <CardHeader className="flex-row items-start justify-between gap-4">
        <div className="space-y-1.5">
          <CardTitle>{t('resources.title')}</CardTitle>
          <CardDescription>{t('resources.description')}</CardDescription>
        </div>
        {canConfigure && (
          <Button size="sm" asChild>
            <Link to={`/app/projects/${projectId}/resources/new`}>
              <Plus /> {t('resources.add')}
            </Link>
          </Button>
        )}
      </CardHeader>
      <CardContent>
        <ErrorMessage error={error} />
        {isLoading ? (
          <Skeleton className="h-14" />
        ) : resources?.length ? (
          <ul className="divide-y rounded-lg border">
            {resources.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
                <Table2 className="text-muted-foreground size-4 shrink-0" aria-hidden />
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium">
                    {r.label}{' '}
                    {!r.enabled && <Badge tone="warning">{t('resources.disabled')}</Badge>}
                  </p>
                  <OperationBadges operations={r.operations} />
                </div>
                {canConfigure && (
                  <Button variant="ghost" size="sm" asChild>
                    <Link to={`/app/resources/${r.id}/edit`}>
                      <Settings2 /> {t('resources.configure')}
                    </Link>
                  </Button>
                )}
                {r.enabled && r.operations.length > 0 && (
                  <Button variant="outline" size="sm" asChild>
                    <Link to={`/app/data/${r.id}`}>
                      {t('resources.open')} <ArrowRight className="rtl:rotate-180" />
                    </Link>
                  </Button>
                )}
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-muted-foreground rounded-lg border border-dashed px-4 py-6 text-center text-sm">
            {t('resources.empty')}
          </p>
        )}
      </CardContent>
    </Card>
  )
}
