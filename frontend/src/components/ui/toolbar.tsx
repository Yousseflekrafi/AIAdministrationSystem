import { LayoutGrid, List, Search } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { cn } from '@/lib/utils'

import { Input } from './input'
import type { ViewMode } from './view-mode'

export function FilterInput({
  value,
  onChange,
  placeholder,
  className,
}: {
  value: string
  onChange: (value: string) => void
  placeholder: string
  className?: string
}) {
  return (
    <div className={cn('relative w-full sm:w-64', className)}>
      <Search className="text-muted-foreground absolute start-2.5 top-2.5 size-4" aria-hidden />
      <Input
        type="search"
        className="ps-8"
        placeholder={placeholder}
        aria-label={placeholder}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </div>
  )
}

/** Grid (cards) / list (table) switch. */
export function ViewToggle({
  value,
  onChange,
}: {
  value: ViewMode
  onChange: (v: ViewMode) => void
}) {
  const { t } = useTranslation()
  return (
    <div
      role="radiogroup"
      aria-label={t('toolbar.view')}
      className="bg-muted inline-flex rounded-md p-0.5"
    >
      {(
        [
          ['grid', LayoutGrid, t('toolbar.cards')],
          ['list', List, t('toolbar.table')],
        ] as const
      ).map(([mode, Icon, label]) => (
        <button
          key={mode}
          type="button"
          role="radio"
          aria-checked={value === mode}
          aria-label={label}
          title={label}
          onClick={() => onChange(mode)}
          className={cn(
            'inline-flex h-8 w-9 items-center justify-center rounded-[5px] transition-colors [&_svg]:size-4',
            value === mode
              ? 'bg-background text-foreground shadow-xs'
              : 'text-muted-foreground hover:text-foreground',
          )}
        >
          <Icon />
        </button>
      ))}
    </div>
  )
}
