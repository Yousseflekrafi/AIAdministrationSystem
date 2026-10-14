import { useTranslation } from 'react-i18next'

import { Reveal } from './reveal'
import { PageHero, Section } from './section'
import { useList } from './use-list'

function LegalDocument({ doc }: { doc: 'terms' | 'privacy' }) {
  const { t } = useTranslation()
  const sections = useList<{ title: string; body: string }>(`site.legal.${doc}.sections`)
  return (
    <>
      <PageHero
        eyebrow={t('site.legal.lastUpdated', { date: t('site.legal.updatedDate') })}
        title={t(`site.legal.${doc}.title`)}
        subtitle={t(`site.legal.${doc}.intro`)}
      />
      <Section className="pt-4 md:pt-8">
        <div className="grid gap-12 lg:grid-cols-[14rem_1fr]">
          <nav aria-label={t('site.legal.contents')} className="hidden lg:block">
            <div className="sticky top-24">
              <p className="mb-3 text-sm font-semibold">{t('site.legal.contents')}</p>
              <ol className="grid gap-2 text-sm">
                {sections.map((section, i) => (
                  <li key={section.title}>
                    <a
                      href={`#section-${i + 1}`}
                      className="text-muted-foreground hover:text-foreground transition-colors"
                    >
                      {i + 1}. {section.title}
                    </a>
                  </li>
                ))}
              </ol>
            </div>
          </nav>
          <div className="grid max-w-3xl gap-6">
            {sections.map((section, i) => (
              <Reveal key={section.title} direction="up">
                <section
                  id={`section-${i + 1}`}
                  className="bg-card scroll-mt-24 rounded-2xl border p-6"
                >
                  <h2 className="mb-2 text-lg font-semibold">
                    {i + 1}. {section.title}
                  </h2>
                  <p className="text-muted-foreground leading-relaxed">{section.body}</p>
                </section>
              </Reveal>
            ))}
          </div>
        </div>
      </Section>
    </>
  )
}

export function TermsPage() {
  return <LegalDocument doc="terms" />
}

export function PrivacyPage() {
  return <LegalDocument doc="privacy" />
}
