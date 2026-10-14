import type { ReactNode } from 'react'

import { cn } from '@/lib/utils'

import { Reveal } from './reveal'

export function Section({
  id,
  className,
  children,
  tinted = false,
}: {
  id?: string
  className?: string
  children: ReactNode
  tinted?: boolean
}) {
  return (
    <section
      id={id}
      className={cn('relative px-4 py-20 sm:px-6 md:py-28', tinted && 'bg-muted/50', className)}
    >
      <div className="mx-auto max-w-6xl">{children}</div>
    </section>
  )
}

export function SectionHeading({
  eyebrow,
  title,
  subtitle,
  className,
}: {
  eyebrow?: string
  title: string
  subtitle?: string
  className?: string
}) {
  return (
    <Reveal className={cn('mx-auto mb-14 max-w-2xl text-center', className)}>
      {eyebrow && (
        <p className="text-primary mb-3 text-sm font-semibold tracking-wide uppercase">{eyebrow}</p>
      )}
      <h2 className="text-3xl font-semibold tracking-tight text-balance md:text-4xl">{title}</h2>
      {subtitle && <p className="text-muted-foreground mt-4 text-lg text-pretty">{subtitle}</p>}
    </Reveal>
  )
}

/** Hero for inner pages: soft glow background and a centered heading. */
export function PageHero({
  eyebrow,
  title,
  subtitle,
}: {
  eyebrow: string
  title: string
  subtitle?: string
}) {
  return (
    <div className="relative overflow-hidden px-4 pt-20 pb-12 sm:px-6 md:pt-28">
      <Glow />
      <div className="relative mx-auto max-w-3xl text-center">
        <Reveal direction="down">
          <p className="text-primary mb-3 text-sm font-semibold tracking-wide uppercase">
            {eyebrow}
          </p>
        </Reveal>
        <Reveal delay={80}>
          <h1 className="text-4xl font-semibold tracking-tight text-balance md:text-5xl">
            {title}
          </h1>
        </Reveal>
        {subtitle && (
          <Reveal delay={160}>
            <p className="text-muted-foreground mt-5 text-lg text-pretty">{subtitle}</p>
          </Reveal>
        )}
      </div>
    </div>
  )
}

/** Two soft, slowly moving color fields. Low chroma so they stay easy on the eyes. */
export function Glow() {
  return (
    <div aria-hidden className="pointer-events-none absolute inset-0 -z-0 overflow-hidden">
      <div className="site-float bg-primary/15 dark:bg-primary/20 absolute start-[8%] -top-32 size-[28rem] rounded-full blur-3xl" />
      <div className="site-drift absolute end-[6%] -top-20 size-[24rem] rounded-full bg-[oklch(0.8_0.08_200/0.22)] blur-3xl dark:bg-[oklch(0.5_0.08_200/0.22)]" />
    </div>
  )
}
