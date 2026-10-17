import {
  AlertCircle,
  ArrowDownRight,
  ArrowRight,
  ArrowUpRight,
  Database,
  Download,
  Minus,
  Plus,
  Sparkles,
} from 'lucide-react'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'
import { toast } from 'sonner'

import { Sparkline } from '@/components/charts/sparkline'
import { AccessLabel } from '@/components/ui/access-label'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { EmptyState, Skeleton } from '@/components/ui/misc'
import { FilterInput, ViewToggle } from '@/components/ui/toolbar'
import { VIEW_MODES } from '@/components/ui/view-mode'
import { useActorLabel } from '@/features/activity/labels'
import { useActiveOrganization } from '@/features/organizations/api'
import { formatDateTime, formatNumber, formatRelative } from '@/lib/format'
import { usePersistentState } from '@/lib/use-persistent-state'
import { cn } from '@/lib/utils'

import { type ResourceOverview, useDataOverview, useExportRecords } from './overview-api'

export type BrowserMode = 'data' | 'ai'

function Trend({ card }: { card: ResourceOverview }) {
  const { t } = useTranslation()
  if (!card.trend) return null
  const change = card.trend.change_pct
  const Icon = change === null || change === 0 ? Minus : change > 0 ? ArrowUpRight : ArrowDownRight
  return (
    <div className="flex items-end gap-3">
      <Sparkline
        points={card.trend.points}
        label={t('browser.trendLabel', { resource: card.label })}
      />
      <span
        className="text-muted-foreground flex items-center gap-0.5 text-xs tabular-nums"
        title={t('browser.trendHint')}
      >
        <Icon className="size-3.5" aria-hidden />
        {change === null
          ? t('browser.thisWeek', { count: card.trend.this_week })
          : `${change > 0 ? '+' : ''}${formatNumber(change, { maximumFractionDigits: 1 })}%`}
      </span>
    </div>
  )
}

function CountLine({ card }: { card: ResourceOverview }) {
  const { t } = useTranslation()
  if (card.error) {
    return (
      <p className="text-destructive flex items-center gap-1.5 text-xs">
        <AlertCircle className="size-3.5 shrink-0" aria-hidden />
        <span className="truncate">{card.error}</span>
      </p>
    )
  }
  return (
    <p className="text-sm">
      <span className="text-lg font-semibold tracking-tight">
        {card.record_count === null ? '—' : formatNumber(card.record_count)}
      </span>{' '}
      <span className="text-muted-foreground">
        {t('browser.records', { count: card.record_count ?? 0 })}
      </span>
      {card.status?.items.map((s) => (
        <span key={s.value} className="text-muted-foreground">
          {' · '}
          <span className="text-foreground font-medium">{formatNumber(s.count)}</span> {s.value}
        </span>
      ))}
    </p>
  )
}

function LastActivity({ card }: { card: ResourceOverview }) {
  const { t } = useTranslation()
  const actor = useActorLabel()
  if (!card.last_activity) return <span>{t('browser.noChanges')}</span>
  return (
    <span title={formatDateTime(card.last_activity.at)}>
      {t('browser.updated', {
        when: formatRelative(card.last_activity.at),
        who: actor(card.last_activity),
      })}
    </span>
  )
}

function QuickActions({
  card,
  mode,
  always,
}: {
  card: ResourceOverview
  mode: BrowserMode
  always?: boolean
}) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const exporter = useExportRecords(card.id)
  const stop = (e: React.MouseEvent) => {
    e.preventDefault()
    e.stopPropagation()
  }
  return (
    <div
      className={cn(
        'flex items-center gap-1 transition-opacity',
        !always &&
          'opacity-100 sm:opacity-0 sm:group-focus-within:opacity-100 sm:group-hover:opacity-100',
      )}
    >
      {mode === 'data' && card.operations.includes('POST') && (
        <Button
          size="sm"
          variant="outline"
          className="h-7 px-2 text-xs"
          onClick={(e) => {
            stop(e)
            void navigate(`/app/data/${card.id}?new=1`)
          }}
        >
          <Plus /> {t('browser.new')}
        </Button>
      )}
      {mode === 'data' && card.can_export && (
        <Button
          size="sm"
          variant="outline"
          className="h-7 px-2 text-xs"
          loading={exporter.isPending}
          onClick={(e) => {
            stop(e)
            exporter.mutate(
              { format: 'xlsx' },
              { onError: () => toast.error(t('browser.exportFailed')) },
            )
          }}
        >
          {!exporter.isPending && <Download />} {t('browser.export')}
        </Button>
      )}
      <Button
        size="sm"
        variant={mode === 'ai' ? 'default' : 'outline'}
        className="h-7 px-2 text-xs"
        onClick={(e) => {
          stop(e)
          void navigate(`/app/data/${card.id}?ask=1`)
        }}
      >
        <Sparkles /> {t('browser.askAI')}
      </Button>
    </div>
  )
}

function ResourceCard({ card, mode }: { card: ResourceOverview; mode: BrowserMode }) {
  return (
    <Link to={`/app/data/${card.id}${mode === 'ai' ? '?ask=1' : ''}`} className="group block">
      <Card className="hover:border-primary/40 flex h-full flex-col gap-3 p-4 transition-[border-color,box-shadow] hover:shadow-md">
        <div className="flex items-center gap-3">
          <div className="bg-accent text-accent-foreground grid size-9 shrink-0 place-items-center rounded-lg">
            {mode === 'ai' ? (
              <Sparkles className="size-4" aria-hidden />
            ) : (
              <Database className="size-4" aria-hidden />
            )}
          </div>
          <p className="min-w-0 flex-1 truncate font-medium">{card.label}</p>
          <ArrowRight
            className="text-muted-foreground size-4 transition-transform group-hover:translate-x-0.5 rtl:rotate-180 rtl:group-hover:-translate-x-0.5"
            aria-hidden
          />
        </div>
        <CountLine card={card} />
        <div className="min-h-8">
          <Trend card={card} />
        </div>
        <div className="text-muted-foreground mt-auto flex flex-wrap items-center gap-x-2 gap-y-1 border-t pt-3 text-xs">
          <AccessLabel operations={card.operations} />
          <span aria-hidden>·</span>
          <LastActivity card={card} />
        </div>
        <QuickActions card={card} mode={mode} always={mode === 'ai'} />
      </Card>
    </Link>
  )
}

function ResourceTable({ cards, mode }: { cards: ResourceOverview[]; mode: BrowserMode }) {
  const { t } = useTranslation()
  return (
    <Card className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="text-muted-foreground border-b text-xs">
          <tr>
            {[
              t('browser.col.resource'),
              t('browser.col.project'),
              t('browser.col.records'),
              t('browser.col.trend'),
              t('browser.col.access'),
              t('browser.col.lastChange'),
              '',
            ].map((h, i) => (
              <th key={i} className="px-3 py-2.5 text-start font-medium whitespace-nowrap">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y">
          {cards.map((card) => (
            <tr key={card.id} className="group hover:bg-accent/30">
              <td className="px-3 py-2.5 font-medium">
                <Link
                  to={`/app/data/${card.id}${mode === 'ai' ? '?ask=1' : ''}`}
                  className="hover:underline"
                >
                  {card.label}
                </Link>
              </td>
              <td className="text-muted-foreground px-3 py-2.5 whitespace-nowrap">
                {card.project_name}
              </td>
              <td className="min-w-64 px-3 py-2.5">
                <CountLine card={card} />
              </td>
              <td className="px-3 py-2.5">
                <Trend card={card} />
              </td>
              <td className="px-3 py-2.5 whitespace-nowrap">
                <AccessLabel operations={card.operations} />
              </td>
              <td className="text-muted-foreground px-3 py-2.5 text-xs whitespace-nowrap">
                <LastActivity card={card} />
              </td>
              <td className="px-3 py-2.5">
                <QuickActions card={card} mode={mode} always={mode === 'ai'} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  )
}

/** Live resource cards (or a table) with a filter and a grid/list switch. */
export function ResourceBrowser({ mode }: { mode: BrowserMode }) {
  const { t } = useTranslation()
  const { organization } = useActiveOrganization()
  const { data = [], isLoading } = useDataOverview(organization?.id)
  const [filter, setFilter] = useState('')
  const [view, setView] = usePersistentState(`aap-browser-view-${mode}`, 'grid', VIEW_MODES)

  const groups = useMemo(() => {
    const term = filter.trim().toLowerCase()
    const matching = data.filter(
      (c) =>
        !term ||
        c.label.toLowerCase().includes(term) ||
        c.project_name.toLowerCase().includes(term),
    )
    const byProject = new Map<string, { name: string; cards: ResourceOverview[] }>()
    for (const card of matching) {
      const group = byProject.get(card.project_id) ?? { name: card.project_name, cards: [] }
      group.cards.push(card)
      byProject.set(card.project_id, group)
    }
    return [...byProject.values()]
  }, [data, filter])

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-2">
        <FilterInput value={filter} onChange={setFilter} placeholder={t('browser.filter')} />
        <span className="text-muted-foreground text-sm">
          {t('browser.count', { count: groups.reduce((n, g) => n + g.cards.length, 0) })}
        </span>
        <div className="ms-auto">
          <ViewToggle value={view} onChange={setView} />
        </div>
      </div>

      {isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
          {Array.from({ length: 3 }, (_, i) => (
            <Skeleton key={i} className="h-48 rounded-xl" />
          ))}
        </div>
      ) : groups.length === 0 ? (
        <EmptyState
          icon={<Database />}
          title={filter ? t('common.noResults') : t('data.noResources')}
        />
      ) : (
        groups.map((group) => (
          <section key={group.name} className="space-y-3">
            <h2 className="text-muted-foreground text-sm font-medium">{group.name}</h2>
            {view === 'grid' ? (
              <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
                {group.cards.map((card) => (
                  <ResourceCard key={card.id} card={card} mode={mode} />
                ))}
              </div>
            ) : (
              <ResourceTable cards={group.cards} mode={mode} />
            )}
          </section>
        ))
      )}
    </div>
  )
}
