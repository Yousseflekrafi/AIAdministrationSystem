import {
  ArrowRight,
  BarChart3,
  Check,
  ClipboardList,
  Database,
  EyeOff,
  Globe2,
  LayoutGrid,
  ListChecks,
  MessagesSquare,
  MousePointerClick,
  PlugZap,
  ShieldCheck,
  Activity,
  UserCog,
  X,
} from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'

import { ReviewsSection } from '@/features/reviews/reviews-section'

import { CtaBand, Faq } from './blocks'
import { FlowDiagram, HeroMock } from './illustrations'
import { Reveal, type RevealDirection } from './reveal'
import { Glow, Section, SectionHeading } from './section'
import { useList } from './use-list'

interface Item {
  title: string
  body: string
}

const STEP_ICONS = [PlugZap, ListChecks, UserCog, MousePointerClick]
const FEATURE_ICONS = [
  LayoutGrid,
  ShieldCheck,
  EyeOff,
  ClipboardList,
  Activity,
  BarChart3,
  MessagesSquare,
  Globe2,
]
// Cards enter from alternating directions so the grid feels alive without being noisy.
const GRID_DIRECTIONS: RevealDirection[] = ['start', 'up', 'down', 'end']

function Hero() {
  const { t } = useTranslation()
  const assurances = useList<string>('site.home.assurances')
  return (
    <div className="relative overflow-hidden px-4 pt-16 pb-24 sm:px-6 md:pt-24 md:pb-32">
      <Glow />
      <div className="relative mx-auto grid max-w-6xl items-center gap-16 lg:grid-cols-[1.05fr_1fr]">
        <div>
          <Reveal direction="down">
            <p className="bg-card/70 text-muted-foreground mb-6 inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-medium backdrop-blur">
              <span className="bg-primary size-1.5 rounded-full" />
              {t('site.home.eyebrow')}
            </p>
          </Reveal>
          <Reveal direction="start" delay={80}>
            <h1 className="text-4xl leading-[1.1] font-semibold tracking-tight text-balance sm:text-5xl lg:text-6xl">
              <span className="site-gradient-text">{t('site.home.title')}</span>
            </h1>
          </Reveal>
          <Reveal direction="start" delay={180}>
            <p className="text-muted-foreground mt-6 max-w-xl text-lg text-pretty">
              {t('site.home.subtitle')}
            </p>
          </Reveal>
          <Reveal direction="up" delay={280}>
            <div className="mt-8 flex flex-wrap gap-3">
              <Button asChild size="lg" className="group">
                <Link to="/auth/register">
                  {t('site.home.ctaPrimary')}
                  <ArrowRight className="transition-transform group-hover:translate-x-0.5 rtl:rotate-180 rtl:group-hover:-translate-x-0.5" />
                </Link>
              </Button>
              <Button asChild size="lg" variant="outline">
                <Link to="/how-it-works">{t('site.home.ctaSecondary')}</Link>
              </Button>
            </div>
          </Reveal>
          <Reveal direction="up" delay={380}>
            <ul className="mt-8 grid gap-2">
              {assurances.map((item) => (
                <li key={item} className="text-muted-foreground flex items-center gap-2 text-sm">
                  <Check className="text-primary size-4 shrink-0" /> {item}
                </li>
              ))}
            </ul>
          </Reveal>
        </div>
        <Reveal direction="end" delay={200} className="pb-16 lg:ps-6">
          <HeroMock />
        </Reveal>
      </div>
    </div>
  )
}

function ProblemSection() {
  const { t } = useTranslation()
  const before = useList<string>('site.home.problem.beforeItems')
  const after = useList<string>('site.home.problem.afterItems')
  return (
    <Section tinted>
      <SectionHeading title={t('site.home.problem.title')} />
      <div className="grid gap-6 md:grid-cols-2">
        <Reveal direction="start" className="bg-card rounded-2xl border p-7">
          <h3 className="text-muted-foreground mb-5 text-sm font-semibold tracking-wide uppercase">
            {t('site.home.problem.before')}
          </h3>
          <ul className="space-y-3.5">
            {before.map((item) => (
              <li key={item} className="text-muted-foreground flex gap-3">
                <X className="mt-0.5 size-5 shrink-0 text-[oklch(0.62_0.14_25)]" /> {item}
              </li>
            ))}
          </ul>
        </Reveal>
        <Reveal
          direction="end"
          delay={120}
          className="bg-card border-primary/30 ring-primary/5 rounded-2xl border p-7 ring-4"
        >
          <h3 className="text-primary mb-5 text-sm font-semibold tracking-wide uppercase">
            {t('site.home.problem.after')}
          </h3>
          <ul className="space-y-3.5">
            {after.map((item) => (
              <li key={item} className="flex gap-3">
                <Check className="text-primary mt-0.5 size-5 shrink-0" /> {item}
              </li>
            ))}
          </ul>
        </Reveal>
      </div>
    </Section>
  )
}

function StepsSection() {
  const { t } = useTranslation()
  const steps = useList<Item>('site.home.steps.items')
  return (
    <Section>
      <SectionHeading eyebrow={t('site.home.steps.eyebrow')} title={t('site.home.steps.title')} />
      <ol className="relative grid gap-6 md:grid-cols-2 lg:grid-cols-4">
        <div
          aria-hidden
          className="via-border absolute inset-x-[12%] top-7 hidden h-px bg-gradient-to-r from-transparent to-transparent lg:block"
        />
        {steps.map((step, i) => {
          const Icon = STEP_ICONS[i] ?? Database
          return (
            <Reveal as="li" key={step.title} direction="up" delay={i * 120} className="relative">
              <div className="bg-card hover:border-primary/40 h-full rounded-2xl border p-6 transition-[border-color,transform,box-shadow] duration-300 hover:-translate-y-1 hover:shadow-md">
                <div className="mb-5 flex items-center gap-3">
                  <span className="bg-primary text-primary-foreground grid size-14 place-items-center rounded-2xl shadow-sm">
                    <Icon className="size-6" />
                  </span>
                  <span className="text-muted-foreground font-mono text-sm">0{i + 1}</span>
                </div>
                <h3 className="mb-2 text-lg font-semibold">{step.title}</h3>
                <p className="text-muted-foreground text-sm leading-relaxed">{step.body}</p>
              </div>
            </Reveal>
          )
        })}
      </ol>
    </Section>
  )
}

function FlowSection() {
  const { t } = useTranslation()
  return (
    <Section tinted>
      <SectionHeading title={t('site.home.flow.title')} subtitle={t('site.home.flow.subtitle')} />
      <Reveal direction="zoom">
        <FlowDiagram />
      </Reveal>
    </Section>
  )
}

function FeaturesSection() {
  const { t } = useTranslation()
  const features = useList<Item>('site.home.features.items')
  return (
    <Section>
      <SectionHeading
        eyebrow={t('site.home.features.eyebrow')}
        title={t('site.home.features.title')}
      />
      <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
        {features.map((feature, i) => {
          const Icon = FEATURE_ICONS[i] ?? LayoutGrid
          return (
            <Reveal
              key={feature.title}
              direction={GRID_DIRECTIONS[i % GRID_DIRECTIONS.length]}
              delay={(i % 4) * 90}
            >
              <div className="group bg-card hover:border-primary/40 h-full rounded-2xl border p-6 transition-[border-color,box-shadow] duration-300 hover:shadow-md">
                <span className="bg-primary/10 text-primary group-hover:bg-primary group-hover:text-primary-foreground mb-4 grid size-11 place-items-center rounded-xl transition-colors duration-300">
                  <Icon className="size-5" />
                </span>
                <h3 className="mb-1.5 font-semibold">{feature.title}</h3>
                <p className="text-muted-foreground text-sm leading-relaxed">{feature.body}</p>
              </div>
            </Reveal>
          )
        })}
      </div>
    </Section>
  )
}

function RolesSection() {
  const { t } = useTranslation()
  const roles = useList<{ role: string; body: string }>('site.home.roles.items')
  return (
    <Section tinted>
      <SectionHeading eyebrow={t('site.home.roles.eyebrow')} title={t('site.home.roles.title')} />
      <div className="grid gap-4 md:grid-cols-5">
        {roles.map((role, i) => (
          <Reveal key={role.role} direction={i % 2 ? 'down' : 'up'} delay={i * 90}>
            <div className="bg-card h-full rounded-2xl border p-5">
              <div className="mb-3 flex items-center gap-1">
                {Array.from({ length: 5 }, (_, level) => (
                  <span
                    key={level}
                    className={
                      level < 5 - i
                        ? 'bg-primary h-1.5 flex-1 rounded-full'
                        : 'bg-muted h-1.5 flex-1 rounded-full'
                    }
                  />
                ))}
              </div>
              <h3 className="mb-1.5 font-semibold">{role.role}</h3>
              <p className="text-muted-foreground text-sm leading-relaxed">{role.body}</p>
            </div>
          </Reveal>
        ))}
      </div>
    </Section>
  )
}

function SecurityAndPricing() {
  const { t } = useTranslation()
  const points = useList<string>('site.home.security.points')
  return (
    <Section>
      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <Reveal
          direction="start"
          className="bg-foreground text-background dark:bg-card dark:text-foreground relative overflow-hidden rounded-3xl p-8 md:p-10 dark:border"
        >
          <ShieldCheck className="text-primary absolute -end-6 -top-6 size-40 opacity-15" />
          <h2 className="mb-3 text-2xl font-semibold tracking-tight md:text-3xl">
            {t('site.home.security.title')}
          </h2>
          <p className="mb-6 max-w-lg opacity-80">{t('site.home.security.body')}</p>
          <ul className="mb-8 grid gap-3 sm:grid-cols-2">
            {points.map((point) => (
              <li key={point} className="flex gap-2.5 text-sm">
                <Check className="text-primary mt-0.5 size-4 shrink-0" />
                <span className="opacity-90">{point}</span>
              </li>
            ))}
          </ul>
          <Button asChild variant="secondary">
            <Link to="/trust">
              {t('site.home.security.cta')} <ArrowRight className="rtl:rotate-180" />
            </Link>
          </Button>
        </Reveal>
        <Reveal
          direction="end"
          delay={120}
          className="bg-primary/8 border-primary/20 flex flex-col justify-between rounded-3xl border p-8 md:p-10"
        >
          <div>
            <h2 className="mb-3 text-2xl font-semibold tracking-tight">
              {t('site.home.pricing.title')}
            </h2>
            <p className="text-muted-foreground">{t('site.home.pricing.body')}</p>
          </div>
          <Button asChild className="mt-8 w-fit">
            <Link to="/pricing">
              {t('site.home.pricing.cta')} <ArrowRight className="rtl:rotate-180" />
            </Link>
          </Button>
        </Reveal>
      </div>
    </Section>
  )
}

export function HomePage() {
  const { t } = useTranslation()
  const faq = useList<{ q: string; a: string }>('site.home.faq.items')
  return (
    <>
      <Hero />
      <ProblemSection />
      <StepsSection />
      <FlowSection />
      <FeaturesSection />
      <RolesSection />
      <SecurityAndPricing />
      <ReviewsSection />
      <Section tinted>
        <SectionHeading title={t('site.home.faq.title')} />
        <Faq items={faq} />
      </Section>
      <CtaBand />
    </>
  )
}
