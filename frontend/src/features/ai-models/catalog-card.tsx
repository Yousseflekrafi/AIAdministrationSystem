import { Play, Plus, Star } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { ErrorMessage } from '@/components/ui/error-message'
import { FormField } from '@/components/ui/form-field'
import { Input, NativeSelect } from '@/components/ui/input'
import { Badge, Skeleton } from '@/components/ui/misc'
import { useAdminCan } from '@/features/admin/api'

import {
  type AdminCatalogModel,
  type AIProvider,
  PROVIDER_NAMES,
  useCatalog,
  useCatalogMutations,
} from './api'

function PriceEditor({ model, disabled }: { model: AdminCatalogModel; disabled: boolean }) {
  const { t } = useTranslation()
  const { update } = useCatalogMutations()
  const [input, setInput] = useState(model.price_input_per_mtok)
  const [output, setOutput] = useState(model.price_output_per_mtok)
  const changed =
    Number(input) !== Number(model.price_input_per_mtok) ||
    Number(output) !== Number(model.price_output_per_mtok)
  return (
    <div className="flex flex-wrap items-end gap-2">
      <FormField label={t('aiModels.input')}>
        <Input
          type="number"
          min={0}
          step="0.01"
          value={input}
          disabled={disabled}
          onChange={(e) => setInput(e.target.value)}
          className="w-24"
        />
      </FormField>
      <FormField label={t('aiModels.output')}>
        <Input
          type="number"
          min={0}
          step="0.01"
          value={output}
          disabled={disabled}
          onChange={(e) => setOutput(e.target.value)}
          className="w-24"
        />
      </FormField>
      {changed && (
        <Button
          size="sm"
          loading={update.isPending}
          onClick={() =>
            update.mutate(
              { id: model.id, price_input_per_mtok: input, price_output_per_mtok: output },
              { onSuccess: () => toast.success(t('aiModels.saved')) },
            )
          }
        >
          {t('common.save')}
        </Button>
      )}
      <ErrorMessage error={update.error} />
    </div>
  )
}

/** Platform staff: the models companies can choose, their prices, default and tests. */
export function CatalogCard() {
  const { t } = useTranslation()
  const { data, isLoading, error } = useCatalog()
  const { add, update, test } = useCatalogMutations()
  const canManage = useAdminCan('platform.system.manage')
  const [adding, setAdding] = useState(false)
  const [form, setForm] = useState({
    label: '',
    provider: 'groq' as AIProvider,
    model: '',
    price_input_per_mtok: '',
    price_output_per_mtok: '',
  })
  const local = form.provider === 'ollama'

  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-start gap-3">
        <div className="min-w-0 flex-1">
          <CardTitle>{t('aiModels.catalogTitle')}</CardTitle>
          <CardDescription>{t('aiModels.catalogDescription')}</CardDescription>
        </div>
        {canManage && (
          <Button variant="outline" onClick={() => setAdding((v) => !v)}>
            <Plus /> {t('aiModels.add')}
          </Button>
        )}
      </CardHeader>
      <CardContent className="grid gap-4">
        <ErrorMessage error={error ?? update.error ?? test.error} />
        {adding && (
          <form
            className="grid gap-3 rounded-lg border p-4 sm:grid-cols-2"
            onSubmit={(e) => {
              e.preventDefault()
              add.mutate(
                {
                  ...form,
                  price_input_per_mtok: local ? '0' : form.price_input_per_mtok,
                  price_output_per_mtok: local ? '0' : form.price_output_per_mtok,
                },
                {
                  onSuccess: () => {
                    toast.success(t('aiModels.added'))
                    setAdding(false)
                  },
                },
              )
            }}
          >
            <ErrorMessage error={add.error} className="sm:col-span-2" />
            <FormField label={t('aiModels.label')}>
              <Input
                value={form.label}
                maxLength={80}
                onChange={(e) => setForm({ ...form, label: e.target.value })}
              />
            </FormField>
            <FormField label={t('aiModels.provider')}>
              <NativeSelect
                value={form.provider}
                onChange={(e) => setForm({ ...form, provider: e.target.value as AIProvider })}
              >
                {(Object.keys(PROVIDER_NAMES) as AIProvider[]).map((p) => (
                  <option key={p} value={p}>
                    {PROVIDER_NAMES[p]}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField label={t('aiModels.modelId')}>
              <Input
                value={form.model}
                maxLength={200}
                placeholder={local ? 'qwen2.5:7b' : 'openai/gpt-oss-120b'}
                onChange={(e) => setForm({ ...form, model: e.target.value })}
              />
            </FormField>
            {!local && (
              <div className="grid grid-cols-2 gap-3">
                <FormField label={t('aiModels.input')}>
                  <Input
                    type="number"
                    min={0}
                    step="0.01"
                    value={form.price_input_per_mtok}
                    onChange={(e) => setForm({ ...form, price_input_per_mtok: e.target.value })}
                  />
                </FormField>
                <FormField label={t('aiModels.output')}>
                  <Input
                    type="number"
                    min={0}
                    step="0.01"
                    value={form.price_output_per_mtok}
                    onChange={(e) => setForm({ ...form, price_output_per_mtok: e.target.value })}
                  />
                </FormField>
              </div>
            )}
            <p className="text-muted-foreground text-xs sm:col-span-2">{t('aiModels.priceHint')}</p>
            <Button
              type="submit"
              loading={add.isPending}
              disabled={
                !form.label.trim() ||
                !form.model.trim() ||
                (!local && (!form.price_input_per_mtok || !form.price_output_per_mtok))
              }
              className="justify-self-start"
            >
              <Plus /> {t('aiModels.add')}
            </Button>
          </form>
        )}
        {isLoading ? (
          <Skeleton className="h-28" />
        ) : (
          <ul className="divide-y rounded-lg border">
            {data?.map((m) => (
              <li key={m.id} className="grid gap-3 p-4 text-sm lg:grid-cols-[1fr_auto]">
                <div className="min-w-0 space-y-1">
                  <p className="flex flex-wrap items-center gap-2 font-medium">
                    {m.label}
                    <Badge>{PROVIDER_NAMES[m.provider]}</Badge>
                    {m.is_default && <Badge tone="primary">{t('aiModels.default')}</Badge>}
                    {!m.enabled && <Badge>{t('aiModels.disabled')}</Badge>}
                    {!m.key_configured && (
                      <Badge tone="warning">{t('aiModels.noKey', { provider: m.provider })}</Badge>
                    )}
                  </p>
                  <p className="text-muted-foreground font-mono text-xs">{m.model}</p>
                  {m.hosted && <PriceEditor model={m} disabled={!canManage} />}
                  {test.variables === m.id && test.data && (
                    <p
                      className={test.data.ok ? 'text-success text-xs' : 'text-destructive text-xs'}
                    >
                      {test.data.ok
                        ? t('aiModels.testOk', { ms: Math.round(test.data.latency_ms ?? 0) })
                        : (test.data.detail ?? test.data.cause)}
                    </p>
                  )}
                </div>
                {canManage && (
                  <div className="flex flex-wrap items-start gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      loading={test.isPending && test.variables === m.id}
                      onClick={() => test.mutate(m.id)}
                    >
                      <Play /> {t('aiModels.test')}
                    </Button>
                    {!m.is_default && m.enabled && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => update.mutate({ id: m.id, is_default: true })}
                      >
                        <Star /> {t('aiModels.makeDefault')}
                      </Button>
                    )}
                    {!m.is_default && (
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => update.mutate({ id: m.id, enabled: !m.enabled })}
                      >
                        {m.enabled ? t('aiModels.disable') : t('aiModels.enable')}
                      </Button>
                    )}
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  )
}
