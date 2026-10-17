import type { LucideIcon } from 'lucide-react'

import { cn } from '@/lib/utils'

/** Underlined tabs for switching sections of one page. */
export function TabBar<T extends string>({
  tabs,
  value,
  onChange,
  label,
}: {
  tabs: { id: T; label: string; icon: LucideIcon }[]
  value: T
  onChange: (tab: T) => void
  label: string
}) {
  return (
    <div role="tablist" aria-label={label} className="mb-4 flex flex-wrap gap-1 border-b">
      {tabs.map((tab) => (
        <button
          key={tab.id}
          type="button"
          role="tab"
          aria-selected={value === tab.id}
          onClick={() => onChange(tab.id)}
          className={cn(
            '-mb-px flex items-center gap-2 border-b-2 px-3 py-2 text-sm',
            value === tab.id
              ? 'border-primary text-foreground font-medium'
              : 'text-muted-foreground hover:text-foreground border-transparent',
          )}
        >
          <tab.icon className="size-4" aria-hidden /> {tab.label}
        </button>
      ))}
    </div>
  )
}
