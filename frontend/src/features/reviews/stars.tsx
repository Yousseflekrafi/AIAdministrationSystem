import { Star } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { cn } from '@/lib/utils'

/** Read-only stars, or a 1-5 picker when `onChange` is given. */
export function Stars({
  value,
  onChange,
  size = 'size-4',
}: {
  value: number
  onChange?: (value: number) => void
  size?: string
}) {
  const { t } = useTranslation()
  const stars = [1, 2, 3, 4, 5]
  if (!onChange) {
    return (
      <span className="flex gap-0.5" role="img" aria-label={t('reviews.stars', { count: value })}>
        {stars.map((n) => (
          <Star
            key={n}
            className={cn(
              size,
              n <= Math.round(value) ? 'fill-warning text-warning' : 'text-muted-foreground/40',
            )}
            aria-hidden
          />
        ))}
      </span>
    )
  }
  return (
    <span className="flex gap-1" role="radiogroup" aria-label={t('reviews.rating')}>
      {stars.map((n) => (
        <button
          key={n}
          type="button"
          role="radio"
          aria-checked={value === n}
          aria-label={t('reviews.stars', { count: n })}
          onClick={() => onChange(n)}
          className="rounded focus-visible:outline-2"
        >
          <Star
            className={cn(
              'size-6',
              n <= value ? 'fill-warning text-warning' : 'text-muted-foreground/40',
            )}
            aria-hidden
          />
        </button>
      ))}
    </span>
  )
}
