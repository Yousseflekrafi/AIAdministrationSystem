import {
  Bot,
  ClipboardCheck,
  Fingerprint,
  Info,
  KeyRound,
  LockKeyhole,
  ServerCog,
  ShieldAlert,
} from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'

import { Reveal, type RevealDirection } from './reveal'
import { PageHero, Section } from './section'
import { useList } from './use-list'

const ICONS = [KeyRound, ServerCog, LockKeyhole, ClipboardCheck, Bot, Fingerprint]
const DIRECTIONS: RevealDirection[] = ['start', 'up', 'end', 'start', 'down', 'end']

export function TrustPage() {
  const { t } = useTranslation()
  const pillars = useList<{ title: string; body: string }>('site.trust.pillars')
  const honesty = useList<string>('site.trust.honesty.items')

  return (
    <>
      <PageHero eyebrow={t('site.trust.eyebrow')} title={t('site.trust.title')} />
      <Section className="pt-0 md:pt-4">
        <Reveal direction="zoom" className="mx-auto mb-16 max-w-3xl text-center">
          <blockquote className="border-primary/30 bg-primary/5 rounded-3xl border px-8 py-8 text-xl font-medium text-balance md:text-2xl">
            “{t('site.trust.promise')}”
          </blockquote>
        </Reveal>
        <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
          {pillars.map((pillar, i) => {
            const Icon = ICONS[i] ?? KeyRound
            return (
              <Reveal key={pillar.title} direction={DIRECTIONS[i] ?? 'up'} delay={(i % 3) * 100}>
                <div className="bg-card h-full rounded-2xl border p-6">
                  <span className="bg-primary/10 text-primary mb-4 grid size-11 place-items-center rounded-xl">
                    <Icon className="size-5" />
                  </span>
                  <h2 className="mb-2 font-semibold">{pillar.title}</h2>
                  <p className="text-muted-foreground text-sm leading-relaxed">{pillar.body}</p>
                </div>
              </Reveal>
            )
          })}
        </div>
      </Section>
      <Section tinted>
        <div className="grid gap-6 lg:grid-cols-2">
          <Reveal direction="start" className="bg-card rounded-3xl border p-8">
            <h2 className="mb-2 flex items-center gap-2.5 text-xl font-semibold">
              <Info className="text-primary size-5" /> {t('site.trust.honesty.title')}
            </h2>
            <p className="text-muted-foreground mb-5">{t('site.trust.honesty.body')}</p>
            <ul className="grid gap-3">
              {honesty.map((item) => (
                <li key={item} className="bg-muted/60 rounded-xl px-4 py-3 text-sm">
                  {item}
                </li>
              ))}
            </ul>
          </Reveal>
          <Reveal
            direction="end"
            delay={120}
            className="bg-card flex flex-col rounded-3xl border p-8"
          >
            <h2 className="mb-2 flex items-center gap-2.5 text-xl font-semibold">
              <ShieldAlert className="text-primary size-5" /> {t('site.trust.disclosure.title')}
            </h2>
            <p className="text-muted-foreground flex-1">{t('site.trust.disclosure.body')}</p>
            <Button asChild className="mt-6 w-fit">
              <Link to="/contact?topic=security">{t('site.nav.contact')}</Link>
            </Button>
          </Reveal>
        </div>
      </Section>
    </>
  )
}
