import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import { Logo } from './logo'
import { PreferencesMenu } from './preferences-menu'

export function AuthLayout({
  title,
  subtitle,
  children,
  footer,
}: {
  title: string
  subtitle?: string
  children: ReactNode
  footer?: ReactNode
}) {
  const { t } = useTranslation()
  return (
    <div className="flex min-h-svh flex-col">
      <header className="flex items-center justify-between px-6 py-4">
        <Logo />
        <PreferencesMenu />
      </header>
      <main className="flex flex-1 items-center justify-center px-4 pb-16">
        <div className="w-full max-w-sm">
          <div className="mb-6 space-y-1.5 text-center">
            <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
            {subtitle && <p className="text-muted-foreground text-sm">{subtitle}</p>}
          </div>
          <div className="bg-card rounded-xl border p-6 shadow-xs">{children}</div>
          {footer && <div className="text-muted-foreground mt-6 text-center text-sm">{footer}</div>}
        </div>
      </main>
      <footer className="text-muted-foreground px-6 py-4 text-center text-xs">
        {t('common.tagline')}
      </footer>
    </div>
  )
}
