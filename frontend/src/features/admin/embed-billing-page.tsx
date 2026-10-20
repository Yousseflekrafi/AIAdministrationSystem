import {
  Activity,
  Archive,
  Bot,
  Building2,
  Code2,
  Download,
  KeyRound,
  MonitorPlay,
} from 'lucide-react'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { ErrorMessage } from '@/components/ui/error-message'
import { Input } from '@/components/ui/input'
import { Badge, EmptyState, PageHeader, Skeleton } from '@/components/ui/misc'
import { StatTile } from '@/components/ui/stat-tile'
import { apiGetFile, saveBlob } from '@/lib/api'
import { formatDate, formatNumber, formatRelative } from '@/lib/format'

import {
  type EmbedKeyBillingRow,
  useAIUsage,
  useArchiveUsage,
  useEmbedKeysBilling,
  useEmbedUsage,
} from './api'

const currentMonth = () => new Date().toISOString().slice(0, 7)

/** Embed keys of one or all companies: who created them, where they run, how much they are used. */
export function EmbedKeysTable({
  rows,
  showOrganization = true,
}: {
  rows: EmbedKeyBillingRow[]
  showOrganization?: boolean
}) {
  const { t } = useTranslation()
  const headers = [
    ...(showOrganization ? ['organization'] : []),
    'key',
    'role',
    'tables',
    'sites',
    'createdBy',
    'lastUsed',
    'sessions',
    'actions',
    'status',
  ]
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="text-muted-foreground border-b text-xs">
          <tr>
            {headers.map((h) => (
              <th key={h} className="px-4 py-2.5 text-start font-medium whitespace-nowrap">
                {t(`billing.col.${h}`)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y">
          {rows.map((k) => (
            <tr key={k.id} className="hover:bg-accent/30 align-top">
              {showOrganization && (
                <td className="px-4 py-2.5">
                  <Link
                    to={`/admin/organizations/${k.organization_id}`}
                    className="font-medium hover:underline"
                  >
                    {k.organization_name}
                  </Link>
                </td>
              )}
              <td className="px-4 py-2.5">
                <span className="block font-medium">{k.name}</span>
                <code className="text-muted-foreground text-xs">{k.key_prefix}…</code>
              </td>
              <td className="px-4 py-2.5">
                <Badge className="font-normal">
                  {t(`roles.${k.role}`, { defaultValue: k.role })}
                </Badge>
              </td>
              <td className="text-muted-foreground max-w-48 px-4 py-2.5">
                {k.tables.join(', ') || '—'}
              </td>
              <td className="text-muted-foreground max-w-56 px-4 py-2.5 break-all">
                {k.allowed_origins.join(', ') || '—'}
              </td>
              <td className="px-4 py-2.5">
                <span className="block">{k.created_by_name ?? '—'}</span>
                <span className="text-muted-foreground text-xs">{formatDate(k.created_at)}</span>
              </td>
              <td className="text-muted-foreground px-4 py-2.5 whitespace-nowrap">
                {k.last_used_at ? formatRelative(k.last_used_at) : t('billing.never')}
              </td>
              <td className="px-4 py-2.5 tabular-nums">{formatNumber(k.sessions_30d)}</td>
              <td className="px-4 py-2.5 tabular-nums">{formatNumber(k.actions_30d)}</td>
              <td className="px-4 py-2.5">
                <Badge tone={k.revoked_at ? 'neutral' : 'success'}>
                  {k.revoked_at ? t('billing.revoked') : t('billing.active')}
                </Badge>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/** AI questions per company for the chosen month: tokens, failures, estimated cost. */
function AIUsageCard({ month }: { month: string }) {
  const { t } = useTranslation()
  const { data, isLoading, error } = useAIUsage(month)
  const [downloading, setDownloading] = useState(false)
  const download = async () => {
    setDownloading(true)
    try {
      const { blob, filename } = await apiGetFile(`/admin/ai/usage.csv?month=${month}`)
      saveBlob(blob, filename)
    } catch {
      toast.error(t('billing.downloadFailed'))
    } finally {
      setDownloading(false)
    }
  }
  const cols = ['organization', 'questions', 'failed', 'inputTokens', 'outputTokens']
  return (
    <Card className="mb-6">
      <CardHeader className="flex flex-row flex-wrap items-start gap-3">
        <div className="min-w-0 flex-1">
          <CardTitle className="flex items-center gap-2">
            <Bot className="size-4" aria-hidden /> {t('aiUsage.title')}
          </CardTitle>
          <CardDescription>
            {t('aiUsage.hint', { provider: data?.provider ?? '…', model: data?.model ?? '…' })}
          </CardDescription>
        </div>
        <Button variant="outline" loading={downloading} onClick={() => void download()}>
          {!downloading && <Download />} {t('billing.downloadCsv')}
        </Button>
      </CardHeader>
      <CardContent className="p-0">
        <ErrorMessage error={error} className="mx-5 mb-3" />
        {data && (
          <p className="text-muted-foreground px-5 pb-3 text-sm">
            {t('aiUsage.totals', {
              questions: formatNumber(data.totals.questions),
              tokens: formatNumber(data.totals.input_tokens + data.totals.output_tokens),
            })}
            {data.priced
              ? ` · ${t('aiUsage.cost', { cost: data.totals.cost_usd.toFixed(2) })}`
              : ` · ${t('aiUsage.noPrice')}`}
          </p>
        )}
        {isLoading ? (
          <Skeleton className="m-5 h-24" />
        ) : !data?.rows.length ? (
          <p className="text-muted-foreground px-5 pb-5 text-sm">{t('aiUsage.empty')}</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-muted-foreground border-y text-xs">
                <tr>
                  {[...cols, ...(data.priced ? ['cost'] : [])].map((h) => (
                    <th key={h} className="px-4 py-2.5 text-start font-medium whitespace-nowrap">
                      {t(`aiUsage.col.${h}`)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y">
                {data.rows.map((r) => (
                  <tr key={r.organization_id} className="hover:bg-accent/30">
                    <td className="px-4 py-2.5">
                      <Link
                        to={`/admin/organizations/${r.organization_id}`}
                        className="font-medium hover:underline"
                      >
                        {r.organization_name}
                      </Link>
                    </td>
                    {[r.questions, r.failed, r.input_tokens, r.output_tokens].map((v, i) => (
                      <td key={i} className="px-4 py-2.5 tabular-nums">
                        {formatNumber(v)}
                      </td>
                    ))}
                    {data.priced && (
                      <td className="px-4 py-2.5 tabular-nums">${r.cost_usd.toFixed(4)}</td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </CardContent>
    </Card>
  )
}

/** Super admin: which companies embed AAP in their apps, and monthly usage for invoicing. */
export function EmbedBillingPage() {
  const { t } = useTranslation()
  const [month, setMonth] = useState(currentMonth)
  const keys = useEmbedKeysBilling()
  const usage = useEmbedUsage(month)
  const [downloading, setDownloading] = useState(false)
  const archive = useArchiveUsage()
  const rows = useMemo(() => keys.data ?? [], [keys.data])
  const kpi = useMemo(() => {
    const active = rows.filter((k) => !k.revoked_at)
    return {
      companies: new Set(active.map((k) => k.organization_id)).size,
      keys: active.length,
      sessions: rows.reduce((a, k) => a + k.sessions_30d, 0),
      actions: rows.reduce((a, k) => a + k.actions_30d, 0),
    }
  }, [rows])
  const download = async () => {
    setDownloading(true)
    try {
      const { blob, filename } = await apiGetFile(`/admin/embeds/usage.csv?month=${month}`)
      saveBlob(blob, filename)
    } catch {
      toast.error(t('billing.downloadFailed'))
    } finally {
      setDownloading(false)
    }
  }

  return (
    <>
      <PageHeader title={t('billing.title')} description={t('billing.description')} />
      <ErrorMessage error={keys.error ?? usage.error} className="mb-4" />
      <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatTile
          icon={<Building2 />}
          label={t('billing.kpi.companies')}
          value={keys.data ? kpi.companies : undefined}
        />
        <StatTile
          icon={<KeyRound />}
          label={t('billing.kpi.keys')}
          value={keys.data ? kpi.keys : undefined}
        />
        <StatTile
          icon={<MonitorPlay />}
          label={t('billing.kpi.sessions')}
          value={keys.data ? kpi.sessions : undefined}
          footer={t('charts.signupsCaption', { days: 30 })}
        />
        <StatTile
          icon={<Activity />}
          label={t('billing.kpi.actions')}
          value={keys.data ? kpi.actions : undefined}
          footer={t('charts.signupsCaption', { days: 30 })}
        />
      </div>

      <Card className="mb-6">
        <CardHeader className="flex flex-row flex-wrap items-start gap-3">
          <div className="min-w-0 flex-1">
            <CardTitle>{t('billing.usageTitle')}</CardTitle>
            <CardDescription>{t('billing.usageHint')}</CardDescription>
          </div>
          <Input
            type="month"
            aria-label={t('billing.month')}
            className="h-9 w-44"
            value={month}
            max={currentMonth()}
            onChange={(e) => e.target.value && setMonth(e.target.value)}
          />
          <Button
            variant="ghost"
            loading={archive.isPending}
            onClick={() =>
              archive.mutate(month, {
                onSuccess: () => toast.success(t('billing.archived', { month })),
                onError: () => toast.error(t('billing.archiveFailed')),
              })
            }
          >
            {!archive.isPending && <Archive />} {t('billing.saveToArchive')}
          </Button>
          <Button variant="outline" loading={downloading} onClick={() => void download()}>
            {!downloading && <Download />} {t('billing.downloadCsv')}
          </Button>
        </CardHeader>
        <CardContent className="p-0">
          {usage.isLoading ? (
            <Skeleton className="m-5 h-24" />
          ) : !usage.data?.rows.length ? (
            <p className="text-muted-foreground px-5 pb-5 text-sm">{t('billing.noUsage')}</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="text-muted-foreground border-y text-xs">
                  <tr>
                    {[
                      'organization',
                      'activeKeys',
                      'keysCreated',
                      'sessions',
                      'visitors',
                      'actions',
                    ].map((h) => (
                      <th key={h} className="px-4 py-2.5 text-start font-medium">
                        {t(`billing.col.${h}`)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {usage.data.rows.map((r) => (
                    <tr key={r.organization_id} className="hover:bg-accent/30">
                      <td className="px-4 py-2.5">
                        <Link
                          to={`/admin/organizations/${r.organization_id}`}
                          className="font-medium hover:underline"
                        >
                          {r.organization_name}
                        </Link>
                      </td>
                      {[r.active_keys, r.keys_created, r.sessions, r.visitors, r.actions].map(
                        (v, i) => (
                          <td key={i} className="px-4 py-2.5 tabular-nums">
                            {formatNumber(v)}
                          </td>
                        ),
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      <AIUsageCard month={month} />

      <Card>
        <CardHeader>
          <CardTitle>{t('billing.keysTitle')}</CardTitle>
          <CardDescription>{t('billing.keysHint')}</CardDescription>
        </CardHeader>
        <CardContent className="p-0">
          {keys.isLoading ? (
            <Skeleton className="m-5 h-24" />
          ) : rows.length === 0 ? (
            <EmptyState
              icon={<Code2 />}
              title={t('billing.empty')}
              description={t('billing.emptyHint')}
            />
          ) : (
            <EmbedKeysTable rows={rows} />
          )}
        </CardContent>
      </Card>
    </>
  )
}
