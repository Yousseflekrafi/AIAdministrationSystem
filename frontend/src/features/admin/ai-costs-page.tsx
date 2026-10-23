import { Bot, Building2, Coins, Download, MessageSquare, Search } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { ErrorMessage } from '@/components/ui/error-message'
import { Input } from '@/components/ui/input'
import { Badge, PageHeader, Skeleton } from '@/components/ui/misc'
import { StatTile } from '@/components/ui/stat-tile'
import { apiGetFile, saveBlob } from '@/lib/api'
import { formatNumber } from '@/lib/format'
import { cn } from '@/lib/utils'

import { useAIUsage } from './api'

const currentMonth = () => new Date().toISOString().slice(0, 7)
const usd = (v: number) =>
  `$${formatNumber(v, { minimumFractionDigits: 2, maximumFractionDigits: v < 1 ? 4 : 2 })}`

/** Super admin: what AI costs this month, per model and per company (for the bill). */
export function AICostsPage() {
  const { t } = useTranslation()
  const [month, setMonth] = useState(currentMonth)
  const [query, setQuery] = useState('')
  const [onlyUsing, setOnlyUsing] = useState(false)
  const { data, isLoading, error } = useAIUsage(month)
  const [downloading, setDownloading] = useState(false)
  const rows = useMemo(
    () =>
      (data?.rows ?? []).filter(
        (r) =>
          (!onlyUsing || r.questions > 0) &&
          r.organization_name.toLowerCase().includes(query.trim().toLowerCase()),
      ),
    [data, query, onlyUsing],
  )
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
  const tokens = (r: { input_tokens: number; output_tokens: number }) =>
    r.input_tokens + r.output_tokens

  return (
    <>
      <PageHeader
        title={t('aiCosts.title')}
        description={t('aiCosts.description')}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Input
              type="month"
              aria-label={t('billing.month')}
              className="h-9 w-44"
              value={month}
              max={currentMonth()}
              onChange={(e) => e.target.value && setMonth(e.target.value)}
            />
            <Button variant="outline" loading={downloading} onClick={() => void download()}>
              {!downloading && <Download />} {t('billing.downloadCsv')}
            </Button>
          </div>
        }
      />
      <ErrorMessage error={error} className="mb-4" />
      <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatTile
          icon={<Coins />}
          label={t('aiCosts.kpi.cost')}
          value={data ? usd(data.totals.cost_usd) : undefined}
          footer={t('aiCosts.kpi.costHint')}
        />
        <StatTile
          icon={<Building2 />}
          label={t('aiCosts.kpi.companies')}
          value={data ? `${data.companies_using} / ${data.companies_total}` : undefined}
          footer={t('aiCosts.kpi.companiesHint')}
        />
        <StatTile
          icon={<MessageSquare />}
          label={t('aiCosts.kpi.questions')}
          value={data ? data.totals.questions : undefined}
          footer={
            data
              ? `${t('aiCosts.kpi.failed', { count: data.totals.failed })} · ${t('aiCosts.kpi.saved', { count: data.totals.cached ?? 0 })}`
              : undefined
          }
        />
        <StatTile
          icon={<Bot />}
          label={t('aiCosts.kpi.tokens')}
          value={data ? tokens(data.totals) : undefined}
        />
      </div>
      {data && !data.priced && (
        <p className="bg-warning/15 mb-6 rounded-lg px-4 py-3 text-sm">{t('aiCosts.noPrices')}</p>
      )}

      <Card className="mb-6">
        <CardHeader>
          <CardTitle>{t('aiCosts.byModel')}</CardTitle>
          <CardDescription>{t('aiCosts.byModelHint')}</CardDescription>
        </CardHeader>
        <CardContent className="p-0">
          {isLoading ? (
            <Skeleton className="m-5 h-20" />
          ) : !data?.by_model.length ? (
            <p className="text-muted-foreground px-5 pb-5 text-sm">{t('aiUsage.empty')}</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="text-muted-foreground border-y text-xs">
                  <tr>
                    {['model', 'companies', 'questions', 'tokens', 'cost'].map((h) => (
                      <th key={h} className="px-4 py-2.5 text-start font-medium whitespace-nowrap">
                        {t(`aiCosts.col.${h}`)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {data.by_model.map((m) => (
                    <tr key={m.model}>
                      <td className="px-4 py-2.5 font-medium">{m.label}</td>
                      <td className="px-4 py-2.5 tabular-nums">{formatNumber(m.companies)}</td>
                      <td className="px-4 py-2.5 tabular-nums">{formatNumber(m.questions)}</td>
                      <td className="px-4 py-2.5 tabular-nums">{formatNumber(tokens(m))}</td>
                      <td className="px-4 py-2.5 font-medium tabular-nums">{usd(m.cost_usd)}</td>
                    </tr>
                  ))}
                </tbody>
                <tfoot className="border-t font-medium">
                  <tr>
                    <td className="px-4 py-2.5">{t('aiCosts.total')}</td>
                    <td className="px-4 py-2.5 tabular-nums">{data.companies_using}</td>
                    <td className="px-4 py-2.5 tabular-nums">
                      {formatNumber(data.totals.questions)}
                    </td>
                    <td className="px-4 py-2.5 tabular-nums">
                      {formatNumber(tokens(data.totals))}
                    </td>
                    <td className="px-4 py-2.5 tabular-nums">{usd(data.totals.cost_usd)}</td>
                  </tr>
                </tfoot>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row flex-wrap items-end gap-3">
          <div className="min-w-0 flex-1">
            <CardTitle>{t('aiCosts.companies')}</CardTitle>
            <CardDescription>{t('aiCosts.companiesHint')}</CardDescription>
          </div>
          <label className="text-muted-foreground flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={onlyUsing}
              onChange={(e) => setOnlyUsing(e.target.checked)}
            />
            {t('aiCosts.onlyUsing')}
          </label>
          <div className="relative w-full sm:w-64">
            <Search className="text-muted-foreground absolute start-2.5 top-2.5 size-4" />
            <Input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={t('aiCosts.search')}
              aria-label={t('aiCosts.search')}
              className="ps-8"
            />
          </div>
        </CardHeader>
        <CardContent className="p-0">
          {isLoading ? (
            <Skeleton className="m-5 h-32" />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="text-muted-foreground border-y text-xs">
                  <tr>
                    {['company', 'currentModel', 'modelsUsed', 'questions', 'tokens', 'cost'].map(
                      (h) => (
                        <th
                          key={h}
                          className="px-4 py-2.5 text-start font-medium whitespace-nowrap"
                        >
                          {t(`aiCosts.col.${h}`)}
                        </th>
                      ),
                    )}
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {rows.map((r) => (
                    <tr
                      key={r.organization_id}
                      className={cn('hover:bg-accent/30', !r.questions && 'text-muted-foreground')}
                    >
                      <td className="px-4 py-2.5">
                        <Link
                          to={`/admin/organizations/${r.organization_id}`}
                          className="text-foreground font-medium hover:underline"
                        >
                          {r.organization_name}
                        </Link>
                      </td>
                      <td className="px-4 py-2.5">
                        <span className="flex flex-wrap items-center gap-1.5">
                          {r.current_model ?? '—'}
                          {r.follows_default && <Badge>{t('aiModels.default')}</Badge>}
                        </span>
                      </td>
                      <td className="px-4 py-2.5">
                        {r.models.length === 0 ? (
                          '—'
                        ) : (
                          <span className="flex flex-col gap-0.5 text-xs">
                            {r.models.map((p) => (
                              <span key={p.model}>
                                {p.label}:{' '}
                                <span className="tabular-nums">
                                  {formatNumber(p.questions)} · {usd(p.cost_usd)}
                                </span>
                              </span>
                            ))}
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-2.5 tabular-nums">
                        {formatNumber(r.questions)}
                        {r.failed > 0 && (
                          <span className="text-muted-foreground text-xs">
                            {' '}
                            ({t('aiCosts.kpi.failed', { count: r.failed })})
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-2.5 tabular-nums">{formatNumber(tokens(r))}</td>
                      <td className="px-4 py-2.5 font-medium tabular-nums">{usd(r.cost_usd)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {rows.length === 0 && (
                <p className="text-muted-foreground px-5 py-5 text-sm">{t('aiCosts.noMatch')}</p>
              )}
            </div>
          )}
        </CardContent>
      </Card>
    </>
  )
}
