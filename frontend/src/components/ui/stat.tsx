import type { ReactNode } from 'react'

import { cn } from '@/lib/utils'

import { Card, CardContent } from './card'
import { Skeleton } from './misc'

export function Stat({
  label,
  value,
  tone = 'default',
  icon,
}: {
  label: string
  value: string | number | undefined
  tone?: 'default' | 'warning' | 'destructive'
  icon?: ReactNode
}) {
  return (
    <Card>
      <CardContent>
        <p className="text-muted-foreground flex items-center gap-1.5 text-sm [&_svg]:size-4">
          {icon}
          {label}
        </p>
        {value === undefined ? (
          <Skeleton className="mt-2 h-7 w-16" />
        ) : (
          <p
            className={cn(
              'mt-1 text-2xl font-semibold tracking-tight tabular-nums',
              tone === 'warning' && value !== 0 && 'text-warning',
              tone === 'destructive' && value !== 0 && 'text-destructive',
            )}
          >
            {value}
          </p>
        )}
      </CardContent>
    </Card>
  )
}
