import { Bot, Database, EyeOff, Filter, Search, ShieldCheck, Sparkles, Users } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { cn } from '@/lib/utils'

import { useList } from './use-list'

/** A stylized, animated preview of the generated admin panel (decorative). */
export function HeroMock() {
  const { t } = useTranslation()
  const columns = useList<string>('site.home.mock.columns')
  const rows = useList<string[]>('site.home.mock.rows')

  return (
    <div className="relative" aria-hidden>
      <div className="bg-card relative overflow-hidden rounded-2xl border shadow-[0_24px_60px_-24px_rgb(30_30_80/0.25)]">
        <div className="flex items-center gap-1.5 border-b px-4 py-3">
          <span className="size-2.5 rounded-full bg-[oklch(0.75_0.12_25)]" />
          <span className="size-2.5 rounded-full bg-[oklch(0.85_0.12_85)]" />
          <span className="size-2.5 rounded-full bg-[oklch(0.75_0.12_150)]" />
          <span className="text-muted-foreground ms-3 text-xs font-medium">
            {t('site.home.mock.title')}
          </span>
        </div>
        <div className="space-y-3 p-4 pb-16">
          <div className="flex flex-wrap items-center gap-2">
            <div className="text-muted-foreground bg-muted/60 flex h-8 flex-1 items-center gap-2 rounded-md border px-2.5 text-xs">
              <Search className="size-3.5" /> {t('site.home.mock.search')}
            </div>
            <div className="bg-primary/10 text-primary flex h-8 items-center gap-1.5 rounded-md px-2.5 text-xs font-medium">
              <Filter className="size-3.5" /> {t('site.home.mock.filter')}
            </div>
          </div>
          <div className="overflow-hidden rounded-lg border">
            <div className="bg-muted/50 text-muted-foreground grid grid-cols-[1.3fr_1.2fr_0.7fr_0.7fr] gap-2 px-3 py-2 text-[11px] font-medium">
              {columns.map((column, i) => (
                <span key={column} className="flex items-center gap-1">
                  {column}
                  {i === 1 && <EyeOff className="size-3" />}
                </span>
              ))}
            </div>
            {rows.map((row, i) => (
              <div
                key={row[0]}
                className="site-row grid grid-cols-[1.3fr_1.2fr_0.7fr_0.7fr] gap-2 border-t px-3 py-2.5 text-xs"
                style={{ animationDelay: `${600 + i * 180}ms` }}
              >
                <span className="truncate font-medium">{row[0]}</span>
                <span className="text-muted-foreground truncate font-mono">{row[1]}</span>
                <span>{row[2]}</span>
                <span
                  className={cn(
                    'w-fit rounded-full px-2 py-0.5 text-[10px] font-medium',
                    i === 2 ? 'bg-warning/20 text-foreground' : 'bg-primary/10 text-primary',
                  )}
                >
                  {row[3]}
                </span>
              </div>
            ))}
          </div>
          <p className="text-muted-foreground flex items-center gap-1.5 text-[11px]">
            <EyeOff className="size-3" /> {t('site.home.mock.masked')}
          </p>
        </div>
      </div>

      {/* Floating AI request card */}
      <div className="site-float bg-card absolute start-[-1rem] -bottom-10 w-[17rem] rounded-xl border p-3 shadow-lg sm:start-[-2.5rem]">
        <div className="flex items-start gap-2">
          <span className="bg-primary/10 text-primary grid size-7 shrink-0 place-items-center rounded-md">
            <Sparkles className="size-4" />
          </span>
          <p className="text-xs leading-relaxed">
            {t('site.home.mock.ask')}
            <span className="site-caret bg-primary ms-0.5 inline-block h-3 w-px align-middle" />
          </p>
        </div>
        <p className="text-primary mt-2 flex items-center gap-1.5 text-[11px] font-medium">
          <ShieldCheck className="size-3.5" /> {t('site.home.mock.allowed')}
        </p>
      </div>
    </div>
  )
}

function FlowNode({
  icon: Icon,
  title,
  detail,
  highlight = false,
}: {
  icon: typeof Database
  title: string
  detail?: string
  highlight?: boolean
}) {
  return (
    <div
      className={cn(
        'bg-card relative z-10 flex flex-col items-center gap-2 rounded-2xl border px-5 py-5 text-center shadow-xs',
        highlight && 'border-primary/40 ring-primary/10 ring-4',
      )}
    >
      <span
        className={cn(
          'grid size-12 place-items-center rounded-xl',
          highlight ? 'bg-primary text-primary-foreground site-pulse' : 'bg-muted text-foreground',
        )}
      >
        <Icon className="size-6" />
      </span>
      <p className="text-sm font-semibold">{title}</p>
      {detail && <p className="text-muted-foreground text-xs">{detail}</p>}
    </div>
  )
}

/** A connector with a dot travelling along it: horizontal on wide screens, vertical on phones. */
function Connector({ delay = 0 }: { delay?: number }) {
  return (
    <div className="relative flex items-center justify-center py-2 md:px-2 md:py-0">
      <div className="bg-border relative h-10 w-px md:h-px md:w-full">
        <span
          className="site-travel-y bg-primary absolute start-1/2 size-2 -translate-x-1/2 rounded-full md:hidden rtl:translate-x-1/2"
          style={{ animationDelay: `${delay}ms` }}
        />
        <span
          className="site-travel-x bg-primary absolute top-1/2 hidden size-2 -translate-y-1/2 rounded-full md:block"
          style={{ animationDelay: `${delay}ms` }}
        />
      </div>
    </div>
  )
}

/** Database → permission engine → team / AI. */
export function FlowDiagram() {
  const { t } = useTranslation()
  return (
    <div className="grid items-center md:grid-cols-[1fr_4rem_1.3fr_4rem_1fr]">
      <FlowNode icon={Database} title={t('site.home.flow.database')} />
      <Connector />
      <FlowNode
        icon={ShieldCheck}
        title={t('site.home.flow.engine')}
        detail={t('site.home.flow.engineDetail')}
        highlight
      />
      <Connector delay={1600} />
      <div className="grid gap-3">
        <FlowNode icon={Users} title={t('site.home.flow.team')} />
        <FlowNode icon={Bot} title={t('site.home.flow.ai')} detail={t('site.home.flow.aiDetail')} />
      </div>
    </div>
  )
}
