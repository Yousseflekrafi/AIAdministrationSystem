import { Cpu, Lock } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { ErrorMessage } from '@/components/ui/error-message'
import { Badge, Skeleton } from '@/components/ui/misc'
import { formatNumber } from '@/lib/format'
import { cn } from '@/lib/utils'

import { PROVIDER_NAMES, useChooseModel, useCompanyModels } from './api'

const usd = (value: string, digits = 2) =>
  `$${formatNumber(Number(value), { minimumFractionDigits: digits, maximumFractionDigits: 4 })}`

/** The AI model that answers this company's questions, with each model's price. */
export function ModelPickerCard({ canChoose }: { canChoose: boolean }) {
  const { t } = useTranslation()
  const { data, isLoading, error } = useCompanyModels()
  const choose = useChooseModel()
  const pick = (id: string | null) =>
    choose.mutate(id, { onSuccess: () => toast.success(t('aiModels.saved')) })

  return (
    <Card className="lg:col-span-2">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Cpu className="size-4" aria-hidden /> {t('aiModels.title')}
        </CardTitle>
        <CardDescription>
          {canChoose ? t('aiModels.description') : t('aiModels.readOnly')}
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-3">
        <ErrorMessage error={error ?? choose.error} />
        {isLoading || !data ? (
          <Skeleton className="h-28" />
        ) : (
          <div
            className="grid gap-3 md:grid-cols-2"
            role="radiogroup"
            aria-label={t('aiModels.title')}
          >
            {data.models.map((m) => {
              const active = data.effective_id === m.id
              return (
                <button
                  key={m.id}
                  type="button"
                  role="radio"
                  aria-checked={active}
                  disabled={!canChoose || choose.isPending}
                  onClick={() => pick(m.id)}
                  className={cn(
                    'rounded-lg border p-4 text-start transition-colors disabled:cursor-default',
                    active
                      ? 'border-primary ring-primary/30 bg-accent/40 ring-2'
                      : 'hover:bg-accent/30',
                  )}
                >
                  <span className="flex flex-wrap items-center gap-2">
                    <span className="font-medium">{m.label}</span>
                    {m.hosted ? (
                      <Badge>{PROVIDER_NAMES[m.provider]}</Badge>
                    ) : (
                      <Badge tone="success">
                        <Lock className="me-1 inline size-3" aria-hidden /> {t('aiModels.private')}
                      </Badge>
                    )}
                    {m.is_default && <Badge tone="primary">{t('aiModels.default')}</Badge>}
                  </span>
                  {m.description && (
                    <span className="text-muted-foreground mt-1 block text-sm">
                      {m.description}
                    </span>
                  )}
                  <span className="mt-3 grid grid-cols-3 gap-2 text-xs">
                    <span>
                      <span className="text-muted-foreground block">{t('aiModels.input')}</span>
                      <span className="tabular-nums">{usd(m.price_input_per_mtok)}</span>
                    </span>
                    <span>
                      <span className="text-muted-foreground block">{t('aiModels.output')}</span>
                      <span className="tabular-nums">{usd(m.price_output_per_mtok)}</span>
                    </span>
                    <span>
                      <span className="text-muted-foreground block">{t('aiModels.per1000')}</span>
                      <span className="font-medium tabular-nums">
                        {Number(m.cost_per_1000_questions) === 0
                          ? t('aiModels.free')
                          : `≈ ${usd(m.cost_per_1000_questions)}`}
                      </span>
                    </span>
                  </span>
                </button>
              )
            })}
          </div>
        )}
        <p className="text-muted-foreground text-xs">{t('aiModels.priceHint')}</p>
        {canChoose && data?.selected_id && (
          <button
            type="button"
            className="text-primary justify-self-start text-sm underline-offset-2 hover:underline"
            onClick={() => pick(null)}
          >
            {t('aiModels.useDefault')}
          </button>
        )}
      </CardContent>
    </Card>
  )
}
