import { Download, KeyRound, ShieldCheck, ShieldOff } from 'lucide-react'
import QRCode from 'qrcode'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { CopyButton } from '@/components/ui/copy-button'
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
import { Input } from '@/components/ui/input'
import { Badge, Skeleton } from '@/components/ui/misc'
import {
  useRecoveryCodes,
  useTwoFactorDisable,
  useTwoFactorEnable,
  useTwoFactorSetup,
  useTwoFactorStatus,
} from '@/features/auth/api'
import { saveBlob } from '@/lib/api'

function CodeInput({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const { t } = useTranslation()
  return (
    <FormField label={t('twoFactor.code')}>
      <Input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        autoComplete="one-time-code"
        maxLength={32}
        className="font-mono tracking-widest"
        placeholder="123 456"
      />
    </FormField>
  )
}

/** Shown once: the person must save these before closing. */
function RecoveryCodes({ codes, onDone }: { codes: string[]; onDone: () => void }) {
  const { t } = useTranslation()
  const text = codes.join('\n')
  return (
    <>
      <DialogHeader>
        <DialogTitle>{t('twoFactor.recoveryTitle')}</DialogTitle>
        <DialogDescription>{t('twoFactor.recoveryHint')}</DialogDescription>
      </DialogHeader>
      <ol
        className="bg-muted grid grid-cols-2 gap-x-6 gap-y-1 rounded-lg p-4 font-mono text-sm"
        dir="ltr"
      >
        {codes.map((c) => (
          <li key={c}>{c}</li>
        ))}
      </ol>
      <DialogFooter className="flex-wrap">
        <span className="me-auto flex items-center gap-1 text-sm">
          <CopyButton value={text} label={t('twoFactor.copyCodes')} /> {t('twoFactor.copyCodes')}
        </span>
        <Button
          variant="outline"
          onClick={() =>
            saveBlob(new Blob([`${text}\n`], { type: 'text/plain' }), 'aap-recovery-codes.txt')
          }
        >
          <Download /> {t('twoFactor.downloadCodes')}
        </Button>
        <Button onClick={onDone}>{t('twoFactor.savedCodes')}</Button>
      </DialogFooter>
    </>
  )
}

function EnableDialog({
  open,
  onOpenChange,
}: {
  open: boolean
  onOpenChange: (o: boolean) => void
}) {
  const { t } = useTranslation()
  const setup = useTwoFactorSetup()
  const enable = useTwoFactorEnable()
  const [qr, setQr] = useState<string | null>(null)
  const [code, setCode] = useState('')
  const { mutate: start, data } = setup

  // Mounted fresh each time the dialog opens: start a new setup.
  useEffect(() => start(), [start])

  useEffect(() => {
    if (data) void QRCode.toDataURL(data.otpauth_uri, { margin: 1, width: 192 }).then(setQr)
  }, [data])

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-md">
        {enable.data ? (
          <RecoveryCodes codes={enable.data.codes} onDone={() => onOpenChange(false)} />
        ) : (
          <>
            <DialogHeader>
              <DialogTitle>{t('twoFactor.setupTitle')}</DialogTitle>
              <DialogDescription>{t('twoFactor.setupHint')}</DialogDescription>
            </DialogHeader>
            <ErrorMessage error={setup.error ?? enable.error} />
            {!data ? (
              <Skeleton className="mx-auto size-48" />
            ) : (
              <div className="grid justify-items-center gap-3">
                {qr && (
                  <img
                    src={qr}
                    alt={t('twoFactor.qrAlt')}
                    className="size-48 rounded-lg border bg-white p-1"
                  />
                )}
                <p className="text-muted-foreground text-center text-xs">
                  {t('twoFactor.manualHint')}
                </p>
                <span
                  className="bg-muted flex items-center gap-1 rounded-md px-2 py-1 font-mono text-xs break-all"
                  dir="ltr"
                >
                  {data.secret.match(/.{1,4}/g)?.join(' ')}
                  <CopyButton value={data.secret} />
                </span>
              </div>
            )}
            <form
              className="grid gap-3"
              onSubmit={(e) => {
                e.preventDefault()
                enable.mutate({ code: code.trim() })
              }}
            >
              <CodeInput value={code} onChange={setCode} />
              <Button
                type="submit"
                loading={enable.isPending}
                disabled={!data || code.trim().length < 6}
              >
                <ShieldCheck /> {t('twoFactor.enable')}
              </Button>
            </form>
          </>
        )}
      </DialogContent>
    </Dialog>
  )
}

function NewCodesDialog({
  open,
  onOpenChange,
}: {
  open: boolean
  onOpenChange: (o: boolean) => void
}) {
  const { t } = useTranslation()
  const regenerate = useRecoveryCodes()
  const [code, setCode] = useState('')
  return (
    <Dialog
      open={open}
      onOpenChange={(o) => {
        if (!o) {
          regenerate.reset()
          setCode('')
        }
        onOpenChange(o)
      }}
    >
      <DialogContent className="max-w-md">
        {regenerate.data ? (
          <RecoveryCodes codes={regenerate.data.codes} onDone={() => onOpenChange(false)} />
        ) : (
          <form
            className="grid gap-4"
            onSubmit={(e) => {
              e.preventDefault()
              regenerate.mutate({ code: code.trim() })
            }}
          >
            <DialogHeader>
              <DialogTitle>{t('twoFactor.newCodesTitle')}</DialogTitle>
              <DialogDescription>{t('twoFactor.newCodesHint')}</DialogDescription>
            </DialogHeader>
            <ErrorMessage error={regenerate.error} />
            <CodeInput value={code} onChange={setCode} />
            <DialogFooter>
              <Button
                type="submit"
                loading={regenerate.isPending}
                disabled={code.trim().length < 6}
              >
                {t('twoFactor.newCodes')}
              </Button>
            </DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  )
}

function DisableDialog({
  open,
  onOpenChange,
}: {
  open: boolean
  onOpenChange: (o: boolean) => void
}) {
  const { t } = useTranslation()
  const disable = useTwoFactorDisable()
  const [password, setPassword] = useState('')
  const [code, setCode] = useState('')
  return (
    <Dialog
      open={open}
      onOpenChange={(o) => {
        if (!o) {
          disable.reset()
          setPassword('')
          setCode('')
        }
        onOpenChange(o)
      }}
    >
      <DialogContent className="max-w-md">
        <form
          className="grid gap-4"
          onSubmit={(e) => {
            e.preventDefault()
            disable.mutate(
              { password, code: code.trim() },
              {
                onSuccess: () => {
                  toast.success(t('twoFactor.disabled'))
                  onOpenChange(false)
                },
              },
            )
          }}
        >
          <DialogHeader>
            <DialogTitle>{t('twoFactor.disableTitle')}</DialogTitle>
            <DialogDescription>{t('twoFactor.disableHint')}</DialogDescription>
          </DialogHeader>
          <ErrorMessage error={disable.error} />
          <FormField label={t('auth.currentPassword')}>
            <Input
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </FormField>
          <CodeInput value={code} onChange={setCode} />
          <DialogFooter>
            <Button
              type="submit"
              variant="destructive"
              loading={disable.isPending}
              disabled={!password || code.trim().length < 6}
            >
              <ShieldOff /> {t('twoFactor.disable')}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

/** Account settings: turn two-factor authentication on or off, manage recovery codes. */
export function TwoFactorCard() {
  const { t } = useTranslation()
  const { data, isLoading } = useTwoFactorStatus()
  const [dialog, setDialog] = useState<'enable' | 'codes' | 'disable' | null>(null)
  const close = (open: boolean) => !open && setDialog(null)
  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-start gap-3">
        <div className="min-w-0 flex-1">
          <CardTitle className="flex items-center gap-2">
            {t('twoFactor.title')}
            {data && (
              <Badge tone={data.enabled ? 'success' : 'neutral'}>
                {data.enabled ? t('twoFactor.on') : t('twoFactor.off')}
              </Badge>
            )}
          </CardTitle>
          <CardDescription>{t('twoFactor.description')}</CardDescription>
        </div>
      </CardHeader>
      <CardContent>
        {isLoading || !data ? (
          <Skeleton className="h-9 w-40" />
        ) : data.enabled ? (
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-muted-foreground me-auto flex items-center gap-1.5 text-sm">
              <KeyRound className="size-4" aria-hidden />
              {t('twoFactor.codesLeft', { count: data.recovery_codes_left })}
            </span>
            <Button variant="outline" onClick={() => setDialog('codes')}>
              {t('twoFactor.newCodes')}
            </Button>
            <Button variant="outline" onClick={() => setDialog('disable')}>
              <ShieldOff /> {t('twoFactor.disable')}
            </Button>
          </div>
        ) : (
          <Button onClick={() => setDialog('enable')}>
            <ShieldCheck /> {t('twoFactor.turnOn')}
          </Button>
        )}
      </CardContent>
      {dialog === 'enable' && <EnableDialog open onOpenChange={close} />}
      <NewCodesDialog open={dialog === 'codes'} onOpenChange={close} />
      <DisableDialog open={dialog === 'disable'} onOpenChange={close} />
    </Card>
  )
}
