import { Code2, Eye, KeyRound, Plus, ShieldCheck, Trash2, TriangleAlert } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Checkbox } from '@/components/ui/checkbox'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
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
import { Input, NativeSelect, Textarea } from '@/components/ui/input'
import { Badge, EmptyState, PageHeader, Skeleton } from '@/components/ui/misc'
import { useDataOverview } from '@/features/data/overview-api'
import { useActiveOrganization, useCan } from '@/features/organizations/api'
import { formatDateTime, formatRelative } from '@/lib/format'
import type { OrgRole } from '@/lib/types'

import {
  type EmbedKey,
  previewToken,
  useCreateEmbedKey,
  useEmbedKeys,
  useRevokeEmbedKey,
} from './api'

const RANK: Record<OrgRole, number> = {
  owner: 50,
  admin: 40,
  developer: 30,
  analyst: 20,
  viewer: 10,
}
const EMBED_ROLES: OrgRole[] = ['viewer', 'analyst', 'developer', 'admin']

function CodeBlock({ code, label }: { code: string; label: string }) {
  return (
    <div className="relative min-w-0">
      <p className="text-muted-foreground mb-1 text-xs font-medium">{label}</p>
      <pre
        className="bg-muted overflow-x-auto rounded-lg border p-3 pe-10 text-xs leading-relaxed"
        dir="ltr"
      >
        <code>{code}</code>
      </pre>
      <CopyButton value={code} className="absolute end-1.5 top-6" />
    </div>
  )
}

function Snippets({ resource }: { resource?: string }) {
  const { t } = useTranslation()
  const host = window.location.origin
  const server = `// Your server (Node.js) — never send the key secret to a browser.
app.get('/your-backend/aap-token', requireLogin, async (req, res) => {
  const r = await fetch('${host}/api/v1/embed/tokens', {
    method: 'POST',
    headers: {
      Authorization: \`Bearer \${process.env.AAP_EMBED_KEY}\`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      external_user: { id: String(req.user.id), name: req.user.name },
    }),
  })
  res.json(await r.json()) // { token, expires_at } — one-time, a few minutes
})`
  const curl = `curl -X POST ${host}/api/v1/embed/tokens \\
  -H "Authorization: Bearer $AAP_EMBED_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{"external_user": {"id": "42", "name": "Nadia"}}'`
  const page = `<div id="aap"></div>
<script src="${host}/embed.js"></script>
<script>
  AAP.mount(document.getElementById('aap'), {
    getToken: () => fetch('/your-backend/aap-token').then((r) => r.json()).then((j) => j.token),${resource ? `\n    resource: '${resource}',` : ''}
    lang: 'en',
  })
</script>`
  return (
    <div className="grid gap-4 xl:grid-cols-2">
      <CodeBlock label={t('embedKeys.step1')} code={server} />
      <div className="grid min-w-0 gap-4">
        <CodeBlock label={t('embedKeys.step2')} code={page} />
        <CodeBlock label={t('embedKeys.curl')} code={curl} />
      </div>
    </div>
  )
}

function CreateKeyDialog({
  open,
  onOpenChange,
  onCreated,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  onCreated: (key: EmbedKey & { secret: string }) => void
}) {
  const { t } = useTranslation()
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] max-w-xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{t('embedKeys.newKey')}</DialogTitle>
          <DialogDescription>{t('embedKeys.newKeyHint')}</DialogDescription>
        </DialogHeader>
        {/* Mounted only while open, so every opening starts from an empty form. */}
        {open && <CreateKeyForm onCancel={() => onOpenChange(false)} onCreated={onCreated} />}
      </DialogContent>
    </Dialog>
  )
}

function CreateKeyForm({
  onCancel,
  onCreated,
}: {
  onCancel: () => void
  onCreated: (key: EmbedKey & { secret: string }) => void
}) {
  const { t } = useTranslation()
  const { organization } = useActiveOrganization()
  const { data: cards = [] } = useDataOverview(organization?.id)
  const create = useCreateEmbedKey(organization?.id ?? '')
  const [name, setName] = useState('')
  const [role, setRole] = useState<OrgRole>('viewer')
  const [resources, setResources] = useState<string[]>([])
  const [origins, setOrigins] = useState('')
  const myRank = RANK[organization?.role ?? 'viewer']
  const originList = origins
    .split(/[\s,]+/)
    .map((o) => o.trim())
    .filter(Boolean)
  const valid = name.trim() && resources.length > 0 && originList.length > 0
  return (
    <form
      className="grid gap-4"
      onSubmit={(e) => {
        e.preventDefault()
        if (!valid) return
        create.mutate(
          { name: name.trim(), role, resource_ids: resources, allowed_origins: originList },
          { onSuccess: (key) => onCreated(key) },
        )
      }}
    >
      <ErrorMessage error={create.error} />
      <FormField label={t('embedKeys.name')}>
        <Input
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder={t('embedKeys.namePlaceholder')}
        />
      </FormField>
      <FormField label={t('embedKeys.role')} hint={t('embedKeys.roleHint')}>
        <NativeSelect value={role} onChange={(e) => setRole(e.target.value as OrgRole)}>
          {EMBED_ROLES.filter((r) => RANK[r] <= myRank).map((r) => (
            <option key={r} value={r}>
              {t(`roles.${r}`)}
            </option>
          ))}
        </NativeSelect>
      </FormField>
      <fieldset className="grid gap-2">
        <legend className="mb-1 text-sm font-medium">{t('embedKeys.resources')}</legend>
        {cards.map((c) => (
          <label key={c.id} className="flex items-center gap-2 text-sm">
            <Checkbox
              checked={resources.includes(c.id)}
              onChange={(e) =>
                setResources((list) =>
                  e.target.checked ? [...list, c.id] : list.filter((x) => x !== c.id),
                )
              }
            />
            {c.label} <span className="text-muted-foreground text-xs">· {c.project_name}</span>
          </label>
        ))}
      </fieldset>
      <FormField label={t('embedKeys.origins')} hint={t('embedKeys.originsHint')}>
        <Textarea
          rows={3}
          value={origins}
          dir="ltr"
          placeholder="https://app.example.com"
          onChange={(e) => setOrigins(e.target.value)}
        />
      </FormField>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onCancel}>
          {t('common.cancel')}
        </Button>
        <Button type="submit" disabled={!valid} loading={create.isPending}>
          {t('embedKeys.create')}
        </Button>
      </DialogFooter>
    </form>
  )
}

/** The real embed, inside AAP: same key, role and resources, AAP's origin allowed for this token only. */
function PreviewDialog({ embedKey, onClose }: { embedKey: EmbedKey | null; onClose: () => void }) {
  const { t, i18n } = useTranslation()
  const { organization } = useActiveOrganization()
  const frame = useRef<HTMLIFrameElement>(null)
  const [height, setHeight] = useState(520)
  const [error, setError] = useState<unknown>(null)
  useEffect(() => {
    if (!embedKey || !organization) return
    const onMessage = (event: MessageEvent) => {
      if (event.origin !== window.location.origin || event.source !== frame.current?.contentWindow)
        return
      const data = event.data as { type?: string; height?: number }
      if (data.type === 'aap:ready') {
        previewToken(organization.id, embedKey.id)
          .then(({ token }) =>
            frame.current?.contentWindow?.postMessage(
              { type: 'aap:init', token, lang: i18n.resolvedLanguage },
              window.location.origin,
            ),
          )
          .catch(setError)
      } else if (data.type === 'aap:resize' && data.height) {
        setHeight(Math.min(Math.max(data.height, 360), 900))
      }
    }
    window.addEventListener('message', onMessage)
    return () => window.removeEventListener('message', onMessage)
  }, [embedKey, organization, i18n.resolvedLanguage])
  return (
    <Dialog open={embedKey !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[92vh] w-[min(96vw,1200px)] max-w-none overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{t('embedKeys.previewTitle', { name: embedKey?.name ?? '' })}</DialogTitle>
          <DialogDescription>{t('embedKeys.previewHint')}</DialogDescription>
        </DialogHeader>
        <ErrorMessage error={error} />
        {embedKey && (
          <div className="rounded-xl border border-dashed p-2">
            <iframe
              ref={frame}
              src="/embed"
              title={embedKey.name}
              className="w-full rounded-lg"
              style={{ height }}
            />
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}

export function EmbedSettingsPage() {
  const { t } = useTranslation()
  const { organization } = useActiveOrganization()
  const canManage = useCan('embed.manage')
  const { data: keys, isLoading, error } = useEmbedKeys(canManage ? organization?.id : undefined)
  const { data: cards = [] } = useDataOverview(organization?.id)
  const revoke = useRevokeEmbedKey(organization?.id ?? '')
  const [creating, setCreating] = useState(false)
  const [created, setCreated] = useState<(EmbedKey & { secret: string }) | null>(null)
  const [revoking, setRevoking] = useState<EmbedKey | null>(null)
  const [preview, setPreview] = useState<EmbedKey | null>(null)
  const labels = useMemo(() => new Map(cards.map((c) => [c.id, c.label])), [cards])
  const firstSlug = cards[0]?.slug

  if (!canManage) {
    return <EmptyState icon={<ShieldCheck />} title={t('embedKeys.noAccess')} />
  }
  return (
    <>
      <PageHeader
        title={t('embedKeys.title')}
        description={t('embedKeys.description')}
        actions={
          <Button onClick={() => setCreating(true)}>
            <Plus /> {t('embedKeys.newKey')}
          </Button>
        }
      />
      <ErrorMessage error={error} className="mb-4" />
      <div className="bg-accent/50 mb-6 flex gap-3 rounded-xl border p-4 text-sm">
        <ShieldCheck className="text-primary mt-0.5 size-5 shrink-0" aria-hidden />
        <p className="text-muted-foreground">{t('embedKeys.howItWorks')}</p>
      </div>

      {isLoading ? (
        <Skeleton className="h-40" />
      ) : !keys?.length ? (
        <EmptyState
          icon={<KeyRound />}
          title={t('embedKeys.empty')}
          description={t('embedKeys.emptyHint')}
          action={
            <Button onClick={() => setCreating(true)}>
              <Plus /> {t('embedKeys.newKey')}
            </Button>
          }
        />
      ) : (
        <Card className="mb-6 overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-muted-foreground border-b text-xs">
              <tr>
                {[
                  t('embedKeys.name'),
                  t('embedKeys.role'),
                  t('embedKeys.resources'),
                  t('embedKeys.origins'),
                  t('embedKeys.lastUsed'),
                  '',
                ].map((h, i) => (
                  <th key={i} className="px-3 py-2.5 text-start font-medium">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y">
              {keys.map((k) => (
                <tr key={k.id} className={k.revoked_at ? 'opacity-60' : undefined}>
                  <td className="px-3 py-2.5">
                    <p className="font-medium">{k.name}</p>
                    <p className="text-muted-foreground font-mono text-xs" dir="ltr">
                      aapk_{k.key_prefix}_••••
                    </p>
                  </td>
                  <td className="px-3 py-2.5">{t(`roles.${k.role}`)}</td>
                  <td className="px-3 py-2.5">
                    <div className="flex flex-wrap gap-1">
                      {k.resource_ids.map((id) => (
                        <Badge key={id} className="font-normal">
                          {labels.get(id) ?? '—'}
                        </Badge>
                      ))}
                    </div>
                  </td>
                  <td className="text-muted-foreground px-3 py-2.5 font-mono text-xs" dir="ltr">
                    {k.allowed_origins.join(', ')}
                  </td>
                  <td className="text-muted-foreground px-3 py-2.5 text-xs whitespace-nowrap">
                    {k.revoked_at ? (
                      <Badge tone="destructive">{t('embedKeys.revoked')}</Badge>
                    ) : k.last_used_at ? (
                      <span title={formatDateTime(k.last_used_at)}>
                        {formatRelative(k.last_used_at)}
                      </span>
                    ) : (
                      t('embedKeys.never')
                    )}
                  </td>
                  <td className="px-3 py-2.5">
                    {!k.revoked_at && (
                      <div className="flex justify-end gap-1">
                        <Button size="sm" variant="outline" onClick={() => setPreview(k)}>
                          <Eye /> {t('embedKeys.preview')}
                        </Button>
                        <Button
                          size="icon"
                          variant="ghost"
                          className="size-8"
                          aria-label={t('embedKeys.revoke')}
                          onClick={() => setRevoking(k)}
                        >
                          <Trash2 />
                        </Button>
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Code2 className="size-4" aria-hidden /> {t('embedKeys.integrate')}
          </CardTitle>
        </CardHeader>
        <CardContent>
          <Snippets resource={firstSlug} />
        </CardContent>
      </Card>

      <CreateKeyDialog
        open={creating}
        onOpenChange={setCreating}
        onCreated={(key) => {
          setCreating(false)
          setCreated(key)
        }}
      />
      <Dialog open={created !== null} onOpenChange={(open) => !open && setCreated(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t('embedKeys.secretTitle')}</DialogTitle>
            <DialogDescription>{t('embedKeys.secretHint')}</DialogDescription>
          </DialogHeader>
          <div className="bg-warning/15 flex gap-2 rounded-md p-3 text-sm">
            <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />{' '}
            {t('embedKeys.secretWarning')}
          </div>
          <div className="bg-muted flex items-center gap-2 rounded-md border p-2">
            <code className="min-w-0 flex-1 truncate font-mono text-xs" dir="ltr">
              {created?.secret}
            </code>
            {created && <CopyButton value={created.secret} />}
          </div>
          <DialogFooter>
            <Button onClick={() => setCreated(null)}>{t('embedKeys.savedIt')}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <ConfirmDialog
        open={revoking !== null}
        onOpenChange={(open) => !open && setRevoking(null)}
        title={t('embedKeys.revokeTitle', { name: revoking?.name ?? '' })}
        description={t('embedKeys.revokeHint')}
        confirmLabel={t('embedKeys.revoke')}
        loading={revoke.isPending}
        error={revoke.error}
        onConfirm={() =>
          revoking &&
          revoke.mutate(revoking.id, {
            onSuccess: () => {
              toast.success(t('embedKeys.revokedToast'))
              setRevoking(null)
            },
          })
        }
      />
      <PreviewDialog embedKey={preview} onClose={() => setPreview(null)} />
    </>
  )
}
