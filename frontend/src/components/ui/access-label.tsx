import { Eye, Pencil, Plus, Trash2 } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { accessLevelOf } from '@/lib/access'
import type { Operation } from '@/lib/types'
import { cn } from '@/lib/utils'

import { Tooltip } from './tooltip'

const ICONS: [Operation, typeof Eye][] = [
  ['GET', Eye],
  ['POST', Plus],
  ['PUT', Pencil],
  ['DELETE', Trash2],
]

/** One calm label ("Read & write") with muted operation icons; details in a tooltip. */
export function AccessLabel({
  operations,
  className,
  showIcons = true,
}: {
  operations: Operation[]
  className?: string
  showIcons?: boolean
}) {
  const { t } = useTranslation()
  const level = accessLevelOf(operations)
  const detail = ICONS.filter(([op]) => operations.includes(op))
    .map(([op]) => t(`access.ops.${op}`))
    .join(' · ')
  return (
    <Tooltip content={t('access.tooltip', { ops: detail })}>
      <span
        tabIndex={0}
        className={cn(
          'text-muted-foreground inline-flex items-center gap-1.5 rounded-md text-xs outline-offset-2',
          className,
        )}
      >
        <span className="text-foreground/80 font-medium">{t(`access.level.${level}`)}</span>
        {showIcons && (
          <span className="flex items-center gap-0.5" aria-hidden>
            {ICONS.map(([op, Icon]) => (
              <Icon
                key={op}
                className={cn('size-3', operations.includes(op) ? 'opacity-70' : 'opacity-20')}
              />
            ))}
          </span>
        )}
      </span>
    </Tooltip>
  )
}
