import {
  ClipboardList,
  Cog,
  Database,
  Eye,
  LayoutGrid,
  PlugZap,
  ScanSearch,
  ShieldCheck,
  ShieldX,
  Play,
  Check,
} from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { CtaBand } from './blocks'
import { Reveal } from './reveal'
import { PageHero, Section, SectionHeading } from './section'
import { useList } from './use-list'

const STEP_ICONS = [PlugZap, ScanSearch, Cog, LayoutGrid, Eye]
const STAGE_ICONS = [ShieldCheck, Cog, ScanSearch, Play, ClipboardList]

export function HowItWorksPage() {
  const { t } = useTranslation()
  const steps = useList<{ title: string; body: string; points: string[] }>('site.how.steps')
  const stages = useList<{ name: string; body: string }>('site.how.pipeline.stages')
  const never = useList<string>('site.how.never.items')

  return (
    <>
      <PageHero
        eyebrow={t('site.how.eyebrow')}
        title={t('site.how.title')}
        subtitle={t('site.how.subtitle')}
      />

      <Section className="pt-8 md:pt-12">
        <ol className="relative mx-auto max-w-4xl">
          <div
            aria-hidden
            className="bg-border absolute start-6 top-4 bottom-4 w-px md:start-1/2"
          />
          {steps.map((step, i) => {
            const Icon = STEP_ICONS[i] ?? Database
            const even = i % 2 === 0
            return (
              <li
                key={step.title}
                className="relative grid gap-6 ps-16 pb-12 md:grid-cols-2 md:gap-16 md:ps-0"
              >
                <span className="bg-primary text-primary-foreground ring-background absolute start-0 top-0 z-10 grid size-12 place-items-center rounded-2xl shadow-sm ring-8 md:start-1/2 md:-translate-x-1/2 rtl:md:translate-x-1/2">
                  <Icon className="size-5" />
                </span>
                <Reveal
                  direction={even ? 'start' : 'end'}
                  className={even ? 'md:pe-10 md:text-end' : 'md:col-start-2 md:ps-10'}
                >
                  <h2 className="mb-2 text-xl font-semibold">{step.title}</h2>
                  <p className="text-muted-foreground mb-4 leading-relaxed">{step.body}</p>
                  <ul className={even ? 'grid gap-2 md:justify-items-end' : 'grid gap-2'}>
                    {step.points.map((point) => (
                      <li key={point} className="flex items-center gap-2 text-sm">
                        <Check className="text-primary size-4 shrink-0" /> {point}
                      </li>
                    ))}
                  </ul>
                </Reveal>
              </li>
            )
          })}
        </ol>
      </Section>

      <Section tinted>
        <SectionHeading
          title={t('site.how.pipeline.title')}
          subtitle={t('site.how.pipeline.subtitle')}
        />
        <ol className="grid gap-4 md:grid-cols-5">
          {stages.map((stage, i) => {
            const Icon = STAGE_ICONS[i] ?? Cog
            return (
              <Reveal as="li" key={stage.name} direction="up" delay={i * 110} className="relative">
                <div className="bg-card h-full rounded-2xl border p-5">
                  <div className="mb-4 flex items-center justify-between">
                    <span className="bg-primary/10 text-primary grid size-10 place-items-center rounded-xl">
                      <Icon className="size-5" />
                    </span>
                    <span className="text-muted-foreground font-mono text-xs">{i + 1}/5</span>
                  </div>
                  <h3 className="mb-1.5 font-semibold">{stage.name}</h3>
                  <p className="text-muted-foreground text-sm leading-relaxed">{stage.body}</p>
                </div>
              </Reveal>
            )
          })}
        </ol>
      </Section>

      <Section>
        <Reveal direction="zoom" className="mx-auto max-w-3xl rounded-3xl border p-8 md:p-10">
          <h2 className="mb-6 flex items-center gap-3 text-2xl font-semibold tracking-tight">
            <ShieldX className="size-7 text-[oklch(0.62_0.14_25)]" /> {t('site.how.never.title')}
          </h2>
          <ul className="grid gap-3 sm:grid-cols-2">
            {never.map((item, i) => (
              <Reveal as="li" key={item} direction={i % 2 ? 'end' : 'start'} delay={i * 80}>
                <div className="bg-muted/50 h-full rounded-xl p-4 text-sm">{item}</div>
              </Reveal>
            ))}
          </ul>
        </Reveal>
      </Section>

      <CtaBand />
    </>
  )
}
