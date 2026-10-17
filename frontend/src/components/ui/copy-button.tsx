import { Check, Copy } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { cn } from '@/lib/utils'

/** Copies a value (an email, a key prefix) and confirms it in place. */
export function CopyButton({
  value,
  label,
  className,
}: {
  value: string
  label?: string
  className?: string
}) {
  const { t } = useTranslation()
  const [copied, setCopied] = useState(false)
  return (
    <button
      type="button"
      aria-label={label ?? t('common.copy')}
      title={label ?? t('common.copy')}
      className={cn(
        'text-muted-foreground hover:text-foreground hover:bg-accent inline-grid size-7 place-items-center rounded-md transition-colors [&_svg]:size-3.5',
        className,
      )}
      onClick={(e) => {
        e.preventDefault()
        e.stopPropagation()
        void navigator.clipboard
          .writeText(value)
          .then(() => {
            setCopied(true)
            toast.success(t('common.copied'))
            setTimeout(() => setCopied(false), 1500)
          })
          .catch(() => toast.error(t('common.copyFailed')))
      }}
    >
      {copied ? <Check /> : <Copy />}
    </button>
  )
}
