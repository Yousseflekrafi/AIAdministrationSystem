import { Check } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

import { Faq } from './blocks'
import { Reveal, type RevealDirection } from './reveal'
import { PageHero, Section } from './section'
import { useList } from './use-list'

interface Plan {
  name: string
  description: string
  cta: string
  features: string[]
}

// Early-access prices (USD). Yearly = 10 months for 12. Kept here, not in the
// locale files, so translations can never change a price.
const PRICES: ({ monthly: number; yearly: number } | null)[] = [
  { monthly: 0, yearly: 0 },
  { monthly: 49, yearly: 41 },
  null,
]
const LINKS = ['/auth/register', '/auth/register', '/contact']
const DIRECTIONS: RevealDirection[] = ['start', 'up', 'end']
const POPULAR = 1

export function PricingPage() {
  const { t, i18n } = useTranslation()
  const [yearly, setYearly] = useState(false)
  const plans = useList<Plan>('site.pricing.plans')
  const faq = useList<{ q: string; a: string }>('site.pricing.faq')
  const currency = new Intl.NumberFormat(i18n.resolvedLanguage ?? 'en', {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: 0,
  })

  return (
    <>
      <PageHero
        eyebrow={t('site.pricing.eyebrow')}
        title={t('site.pricing.title')}
        subtitle={t('site.pricing.subtitle')}
      />
      <Section className="pt-4 md:pt-6">
        <Reveal direction="down" className="mb-12 flex justify-center">
          <div role="radiogroup" className="bg-muted inline-flex rounded-full p-1 text-sm">
            {[false, true].map((value) => (
              <button
                key={String(value)}
                type="button"
                role="radio"
                aria-checked={yearly === value}
                onClick={() => setYearly(value)}
                className={cn(
                  'rounded-full px-4 py-1.5 font-medium transition-all duration-300',
                  yearly === value
                    ? 'bg-background text-foreground shadow-sm'
                    : 'text-muted-foreground hover:text-foreground',
                )}
              >
                {value ? t('site.pricing.yearly') : t('site.pricing.monthly')}
                {value && (
                  <span className="bg-primary/10 text-primary ms-2 rounded-full px-2 py-0.5 text-xs">
                    {t('site.pricing.yearlySave')}
                  </span>
                )}
              </button>
            ))}
          </div>
        </Reveal>

        <div className="grid items-stretch gap-6 lg:grid-cols-3">
          {plans.map((plan, i) => {
            const price = PRICES[i]
            const popular = i === POPULAR
            return (
              <Reveal key={plan.name} direction={DIRECTIONS[i] ?? 'up'} delay={i * 100}>
                <div
                  className={cn(
                    'bg-card relative flex h-full flex-col rounded-3xl border p-8 transition-shadow duration-300 hover:shadow-lg',
                    popular && 'border-primary/50 ring-primary/10 shadow-md ring-4',
                  )}
                >
                  {popular && (
                    <span className="bg-primary text-primary-foreground absolute start-8 -top-3 rounded-full px-3 py-1 text-xs font-medium">
                      {t('site.pricing.popular')}
                    </span>
                  )}
                  <h2 className="text-lg font-semibold">{plan.name}</h2>
                  <p className="text-muted-foreground mt-1 min-h-10 text-sm">{plan.description}</p>
                  <div className="mt-6 flex min-h-16 items-end gap-1.5">
                    {price ? (
                      <>
                        <span
                          key={String(yearly)}
                          className="site-row text-4xl font-semibold tracking-tight tabular-nums"
                        >
                          {currency.format(yearly ? price.yearly : price.monthly)}
                        </span>
                        <span className="text-muted-foreground pb-1 text-sm">
                          {t('site.pricing.perMonth')}
                          {yearly && price.yearly > 0 && (
                            <span className="block text-xs">{t('site.pricing.billedYearly')}</span>
                          )}
                        </span>
                      </>
                    ) : (
                      <span className="text-4xl font-semibold tracking-tight">
                        {t('site.pricing.custom')}
                      </span>
                    )}
                  </div>
                  <Button asChild className="mt-6 w-full" variant={popular ? 'default' : 'outline'}>
                    <Link to={LINKS[i] ?? '/contact'}>{plan.cta}</Link>
                  </Button>
                  <ul className="mt-8 grid gap-3">
                    {plan.features.map((feature) => (
                      <li key={feature} className="flex gap-2.5 text-sm">
                        <Check className="text-primary mt-0.5 size-4 shrink-0" /> {feature}
                      </li>
                    ))}
                  </ul>
                </div>
              </Reveal>
            )
          })}
        </div>
        <Reveal>
          <p className="text-muted-foreground mt-8 text-center text-xs">{t('site.pricing.note')}</p>
        </Reveal>
      </Section>
      <Section tinted>
        <Faq items={faq} />
      </Section>
    </>
  )
}
