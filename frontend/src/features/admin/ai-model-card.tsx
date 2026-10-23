import { CheckCircle2, Download, Play, XCircle } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { ErrorMessage } from '@/components/ui/error-message'
import { Skeleton } from '@/components/ui/misc'
import { formatNumber } from '@/lib/format'
import { cn } from '@/lib/utils'

import { useAdminCan, useAIModelStatus, usePullAIModel, useTestAIModel } from './api'

function Check({ ok, label, hint }: { ok: boolean; label: string; hint?: string }) {
  return (
    <li className="flex items-start gap-2 text-sm">
      {ok ? (
        <CheckCircle2 className="text-success mt-0.5 size-4 shrink-0" aria-hidden />
      ) : (
        <XCircle className="text-destructive mt-0.5 size-4 shrink-0" aria-hidden />
      )}
      <span>
        <span className={cn(!ok && 'font-medium')}>{label}</span>
        {hint && <span className="text-muted-foreground block text-xs">{hint}</span>}
      </span>
    </li>
  )
}

const PROVIDERS: Record<string, string> = {
  groq: 'Groq',
  openai: 'OpenAI',
  anthropic: 'Anthropic',
  ollama: 'Ollama',
}
const providerName = (id: string) => PROVIDERS[id] ?? id

const gb = (bytes: number | null) => (bytes ? `${formatNumber(bytes / 1e9)} GB` : '')

/** "Why doesn't the AI answer?" — status, a real test question, and model download. */
export function AIModelCard() {
  const { t } = useTranslation()
  const { data: s, error } = useAIModelStatus()
  const test = useTestAIModel()
  const pull = usePullAIModel()
  const canManage = useAdminCan('platform.system.manage')
  const result = test.data
  const pulling = s?.pull.state === 'running'
  const progress =
    s?.pull.total && s.pull.completed ? Math.round((s.pull.completed / s.pull.total) * 100) : null

  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-start gap-3">
        <div className="min-w-0 flex-1">
          <CardTitle>{t('aiModel.title')}</CardTitle>
          <CardDescription>{t('aiModel.description')}</CardDescription>
        </div>
        {canManage && (
          <div className="flex flex-wrap gap-2">
            {s && !s.hosted && s.reachable && !s.model_installed && (
              <Button
                variant="outline"
                loading={pull.isPending || pulling}
                onClick={() => pull.mutate()}
              >
                {!pulling && <Download />} {t('aiModel.download', { model: s.model })}
              </Button>
            )}
            <Button loading={test.isPending} onClick={() => test.mutate()}>
              {!test.isPending && <Play />} {t('aiModel.test')}
            </Button>
          </div>
        )}
      </CardHeader>
      <CardContent className="space-y-4">
        <ErrorMessage error={error ?? test.error ?? pull.error} />
        {!s ? (
          <Skeleton className="h-24" />
        ) : (
          <>
            {s.hosted ? (
              <ul className="grid gap-2 sm:grid-cols-2">
                <Check
                  ok={s.key_status === 'ok'}
                  label={t(`aiModel.hosted.key.${s.key_status ?? 'unknown'}`, {
                    provider: providerName(s.provider),
                  })}
                  hint={s.key_status === 'ok' ? s.base_url : t('aiModel.hosted.keyHint')}
                />
                <Check
                  ok={s.model_installed}
                  label={
                    s.model_installed
                      ? t('aiModel.hosted.model', { model: s.model })
                      : t('aiModel.hosted.noModel', { model: s.model })
                  }
                  hint={s.model_installed ? undefined : t('aiModel.hosted.noModelHint')}
                />
                <Check ok label={t('aiModel.hosted.settings', { timeout: s.timeout_seconds })} />
                {!s.model_installed && (s.available_models?.length ?? 0) > 0 && (
                  <li className="text-sm sm:col-span-2">
                    <p className="mb-1.5">{t('aiModel.hosted.available')}</p>
                    <div className="flex flex-wrap gap-1.5">
                      {s.available_models?.map((m) => (
                        <code key={m} className="bg-muted rounded px-1.5 py-0.5 text-xs">
                          {m}
                        </code>
                      ))}
                    </div>
                    <p className="text-muted-foreground mt-1.5 text-xs">
                      {t('aiModel.hosted.availableHint')}
                    </p>
                  </li>
                )}
              </ul>
            ) : (
              <ul className="grid gap-2 sm:grid-cols-2">
                <Check
                  ok={s.reachable}
                  label={
                    s.reachable
                      ? t('aiModel.reachable', { version: s.version ?? '?' })
                      : t('aiModel.unreachable')
                  }
                  hint={
                    s.reachable ? s.base_url : t('aiModel.unreachableHint', { url: s.base_url })
                  }
                />
                <Check
                  ok={s.model_installed}
                  label={
                    s.model_installed
                      ? t('aiModel.installed', { model: s.model })
                      : t('aiModel.notInstalled', { model: s.model })
                  }
                  hint={
                    s.model_installed
                      ? gb(s.installed.find((m) => m.name.startsWith(s.model))?.size ?? null)
                      : t('aiModel.notInstalledHint')
                  }
                />
                <Check
                  ok={s.model_loaded}
                  label={s.model_loaded ? t('aiModel.loaded') : t('aiModel.notLoaded')}
                  hint={t('aiModel.keepAlive', { value: s.keep_alive })}
                />
                <Check
                  ok
                  label={t('aiModel.settings', {
                    timeout: s.timeout_seconds,
                    ctx: formatNumber(s.num_ctx),
                  })}
                />
              </ul>
            )}
            {s.pull.state !== 'idle' && (
              <div className="rounded-lg border p-3 text-sm">
                <p className="font-medium">
                  {t(`aiModel.pull.${s.pull.state}`, { model: s.model })}
                  {progress !== null && pulling && ` · ${progress}%`}
                </p>
                {pulling && (
                  <div className="bg-muted mt-2 h-2 overflow-hidden rounded-full">
                    <div
                      className="bg-primary h-full transition-all"
                      style={{ width: `${progress ?? 2}%` }}
                    />
                  </div>
                )}
                {s.pull.error && <p className="text-destructive mt-1 text-xs">{s.pull.error}</p>}
              </div>
            )}
            {result && (
              <div
                className={cn(
                  'space-y-2 rounded-lg border p-3 text-sm',
                  result.ok && result.expected ? 'bg-success/10' : 'bg-destructive/10',
                )}
                role="status"
              >
                <p className="font-medium">
                  {result.ok
                    ? result.expected
                      ? t('aiModel.result.ok')
                      : t('aiModel.result.unexpected')
                    : t(`aiModel.cause.${result.cause ?? 'unknown'}`, {
                        defaultValue: result.cause ?? '',
                      })}
                  {result.latency_ms !== null &&
                    ` · ${t('aiModel.seconds', { value: formatNumber(result.latency_ms / 1000) })}`}
                </p>
                {result.detail && (
                  <p className="text-muted-foreground font-mono text-xs">{result.detail}</p>
                )}
                {result.intent && (
                  <pre className="bg-background overflow-x-auto rounded-md p-2 text-xs" dir="ltr">
                    {JSON.stringify(result.intent)}
                  </pre>
                )}
                {result.advice.length > 0 && (
                  <ul className="list-disc space-y-1 ps-5">
                    {result.advice.map((a) => (
                      <li key={a}>{t(`aiModel.advice.${a}`, { model: s.model })}</li>
                    ))}
                  </ul>
                )}
              </div>
            )}
          </>
        )}
      </CardContent>
    </Card>
  )
}
