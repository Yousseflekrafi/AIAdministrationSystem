import { AlertCircle } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { ApiError } from '@/lib/api'

/** Shows an API error with its request ID so users can report it. */
export function ErrorMessage({ error, className }: { error: unknown; className?: string }) {
  const { t } = useTranslation()
  if (!error) return null
  const message = error instanceof ApiError ? error.message : t('common.genericError')
  const requestId = error instanceof ApiError ? error.requestId : null
  return (
    <div
      role="alert"
      className={`border-destructive/30 bg-destructive/5 text-destructive flex gap-2 rounded-md border px-3 py-2 text-sm ${className ?? ''}`}
    >
      <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
      <div>
        <p>{message}</p>
        {requestId && (
          <p className="text-destructive/70 mt-0.5 font-mono text-xs">
            {t('common.requestId', { id: requestId })}
          </p>
        )}
      </div>
    </div>
  )
}
