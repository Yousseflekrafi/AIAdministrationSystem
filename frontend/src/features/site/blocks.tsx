import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'

import { Reveal } from './reveal'
import { Section } from './section'

export function Faq({ items }: { items: { q: string; a: string }[] }) {
  return (
    <div className="mx-auto grid max-w-3xl gap-3">
      {items.map((item, i) => (
        <Reveal key={item.q} direction="up" delay={i * 70}>
          <details className="group bg-card rounded-xl border px-5 py-4 open:shadow-sm">
            <summary className="flex cursor-pointer list-none items-center justify-between gap-4 font-medium">
              {item.q}
              <span className="text-muted-foreground transition-transform duration-300 group-open:rotate-45">
                +
              </span>
            </summary>
            <p className="text-muted-foreground mt-3 text-sm leading-relaxed">{item.a}</p>
          </details>
        </Reveal>
      ))}
    </div>
  )
}

export function CtaBand() {
  const { t } = useTranslation()
  return (
    <Section>
      <Reveal
        direction="zoom"
        className="bg-primary text-primary-foreground relative overflow-hidden rounded-3xl px-8 py-14 text-center md:px-16"
      >
        <div
          aria-hidden
          className="site-drift absolute -start-24 -top-24 size-72 rounded-full bg-white/10 blur-2xl"
        />
        <div
          aria-hidden
          className="site-float absolute -end-16 -bottom-24 size-72 rounded-full bg-white/10 blur-2xl"
        />
        <h2 className="relative text-3xl font-semibold tracking-tight text-balance md:text-4xl">
          {t('site.home.cta.title')}
        </h2>
        <p className="relative mt-4 text-lg opacity-85">{t('site.home.cta.body')}</p>
        <div className="relative mt-8 flex flex-wrap justify-center gap-3">
          <Button asChild size="lg" variant="secondary">
            <Link to="/auth/register">{t('site.home.cta.primary')}</Link>
          </Button>
          <Button
            asChild
            size="lg"
            variant="ghost"
            className="text-primary-foreground hover:text-primary-foreground hover:bg-white/10"
          >
            <Link to="/contact">{t('site.home.cta.secondary')}</Link>
          </Button>
        </div>
      </Reveal>
    </Section>
  )
}
