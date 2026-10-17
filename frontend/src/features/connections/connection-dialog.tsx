import { zodResolver } from '@hookform/resolvers/zod'
import { AlertTriangle, CheckCircle2, ShieldCheck, XCircle } from 'lucide-react'
import { useEffect } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { z } from 'zod'

import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { ErrorMessage } from '@/components/ui/error-message'
import { FormField } from '@/components/ui/form-field'
import { Input, NativeSelect } from '@/components/ui/input'
import type { Connection, ConnectionTestResult } from '@/lib/types'
import { DATABASE_ENGINES, SSL_MODES } from '@/lib/types'

import { useSaveConnection } from './api'

export function TestResultPanel({ result }: { result: ConnectionTestResult }) {
  const { t } = useTranslation()
  const ok = result.status === 'healthy'
  return (
    <div
      role="status"
      className={`rounded-md border px-3 py-2 text-sm ${ok ? 'border-success/40 bg-success/5' : 'border-destructive/30 bg-destructive/5'}`}
    >
      <p className="flex items-center gap-2 font-medium">
        {ok ? (
          <CheckCircle2 className="text-success size-4" />
        ) : (
          <XCircle className="text-destructive size-4" />
        )}
        {t(`connectionStatus.${result.status}`)} — {result.message}
      </p>
      {ok && (
        <p className="text-muted-foreground mt-1 text-xs">
          {result.server_version &&
            t('connections.serverVersion', { version: result.server_version })}
          {result.latency_ms !== null &&
            ` · ${t('connections.latency', { ms: result.latency_ms })}`}
        </p>
      )}
      {result.warnings.map((w) => (
        <p key={w} className="text-foreground mt-2 flex gap-2 text-xs">
          <AlertTriangle className="text-warning size-4 shrink-0" aria-hidden /> {w}
        </p>
      ))}
    </div>
  )
}

export function ConnectionDialog({
  projectId,
  connection,
  open,
  onOpenChange,
}: {
  projectId: string
  connection?: Connection | null
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const { t } = useTranslation()
  const save = useSaveConnection(projectId)
  const editing = Boolean(connection)
  const schema = z.object({
    name: z.string().trim().min(1, t('auth.required')).max(120),
    host: z.string().trim().min(1, t('auth.required')).max(255),
    port: z.coerce.number<string | number>().int().min(1).max(65535),
    database: z.string().trim().min(1, t('auth.required')).max(128),
    username: z.string().trim().min(1, t('auth.required')).max(128),
    password: editing ? z.string().max(512) : z.string().min(1, t('auth.required')).max(512),
    ssl_mode: z.enum(SSL_MODES),
    engine: z.enum(DATABASE_ENGINES),
  })
  type Values = z.infer<typeof schema>
  const defaults: Values = {
    name: connection?.name ?? '',
    host: connection?.host ?? '',
    port: connection?.port ?? 5432,
    database: connection?.database ?? '',
    username: connection?.username ?? '',
    password: '',
    ssl_mode: connection?.ssl_mode ?? 'prefer',
    engine: connection?.engine ?? 'postgresql',
  }
  const form = useForm<z.input<typeof schema>, unknown, Values>({
    resolver: zodResolver(schema),
    defaultValues: defaults,
  })

  useEffect(() => {
    if (open) {
      form.reset(defaults)
      save.reset()
    }
    // Reset only when the dialog opens or the target changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, connection?.id])

  const onSubmit = form.handleSubmit(({ password, engine, ...rest }) =>
    save.mutate(
      {
        id: connection?.id,
        // The engine is chosen once, when the connection is created.
        body: {
          ...(editing ? rest : { ...rest, engine }),
          ...(password ? { password } : {}),
        },
      },
      {
        onSuccess: (saved) => {
          toast.success(t('connections.saved'))
          if (!saved.test || saved.test.status === 'healthy') onOpenChange(false)
        },
      },
    ),
  )

  const errors = form.formState.errors
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>{editing ? t('connections.edit') : t('connections.add')}</DialogTitle>
          <DialogDescription className="flex gap-2">
            <ShieldCheck className="text-primary mt-0.5 size-4 shrink-0" aria-hidden />
            {t('connections.credentialsNote')}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={onSubmit} className="grid gap-4" noValidate>
          <ErrorMessage error={save.error} />
          {save.data?.test && <TestResultPanel result={save.data.test} />}
          <FormField label={t('connections.engine')} hint={t('connections.engineHint')}>
            <NativeSelect
              disabled={editing}
              {...form.register('engine', {
                onChange: (e: { target: { value: string } }) => {
                  // Switch to the engine's usual port unless the user typed another one.
                  const port = String(form.getValues('port'))
                  if (port === '5432' || port === '3306')
                    form.setValue('port', e.target.value === 'mysql' ? 3306 : 5432)
                },
              })}
            >
              <option value="postgresql">PostgreSQL</option>
              <option value="mysql">MySQL / MariaDB</option>
              <option value="mongodb" disabled>
                MongoDB — {t('connections.comingSoon')}
              </option>
            </NativeSelect>
          </FormField>
          <FormField label={t('connections.name')} error={errors.name?.message}>
            <Input autoFocus placeholder="Production" {...form.register('name')} />
          </FormField>
          <div className="grid grid-cols-[1fr_7rem] gap-3">
            <FormField label={t('connections.host')} error={errors.host?.message}>
              <Input placeholder="db.example.com" autoComplete="off" {...form.register('host')} />
            </FormField>
            <FormField label={t('connections.port')} error={errors.port?.message}>
              <Input type="number" {...form.register('port')} />
            </FormField>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <FormField label={t('connections.database')} error={errors.database?.message}>
              <Input autoComplete="off" {...form.register('database')} />
            </FormField>
            <FormField label={t('connections.username')} error={errors.username?.message}>
              <Input autoComplete="off" {...form.register('username')} />
            </FormField>
          </div>
          <FormField
            label={t('connections.password')}
            hint={editing ? t('connections.passwordUnchanged') : t('connections.leastPrivilege')}
            error={errors.password?.message}
          >
            <Input type="password" autoComplete="new-password" {...form.register('password')} />
          </FormField>
          <FormField label={t('connections.sslMode')}>
            <NativeSelect {...form.register('ssl_mode')}>
              {SSL_MODES.map((mode) => (
                <option key={mode} value={mode}>
                  {mode}
                </option>
              ))}
            </NativeSelect>
          </FormField>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t('common.close')}
            </Button>
            <Button type="submit" loading={save.isPending}>
              {t('common.save')}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
