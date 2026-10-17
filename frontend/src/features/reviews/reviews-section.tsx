import { Quote } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { Reveal } from '@/features/site/reveal'
import { Section, SectionHeading } from '@/features/site/section'
import { formatNumber } from '@/lib/format'

import { usePublicReviews } from './api'
import { Stars } from './stars'

/** Real, approved customer reviews; the section is hidden until there is one. */
export function ReviewsSection() {
  const { t } = useTranslation()
  const { data } = usePublicReviews()
  if (!data?.items.length) return null
  return (
    <Section tinted id="reviews">
      <SectionHeading
        eyebrow={t('reviews.eyebrow')}
        title={t('reviews.homeTitle')}
        subtitle={t('reviews.homeSubtitle', {
          average: formatNumber(data.average ?? 0, { maximumFractionDigits: 1 }),
          count: data.count,
        })}
      />
      <div className="mb-10 flex justify-center">
        <Stars value={data.average ?? 0} size="size-6" />
      </div>
      <div className="flex flex-wrap justify-center gap-5">
        {data.items.map((r, i) => (
          <Reveal
            key={r.id}
            delay={i * 80}
            className="w-full md:w-[calc(50%-0.625rem)] lg:w-[calc(33.333%-0.834rem)]"
          >
            <figure className="bg-background flex h-full flex-col gap-3 rounded-2xl border p-6 shadow-sm">
              <div className="flex items-center justify-between">
                <Stars value={r.rating} />
                <Quote className="text-primary/30 size-6 rtl:-scale-x-100" aria-hidden />
              </div>
              <p className="font-semibold">{r.title}</p>
              <blockquote className="text-muted-foreground flex-1 text-sm leading-relaxed">
                {r.body}
              </blockquote>
              <figcaption className="border-t pt-3 text-sm">
                <span className="font-medium">{r.display_name}</span>
                {r.company && <span className="text-muted-foreground"> · {r.company}</span>}
              </figcaption>
            </figure>
          </Reveal>
        ))}
      </div>
    </Section>
  )
}
