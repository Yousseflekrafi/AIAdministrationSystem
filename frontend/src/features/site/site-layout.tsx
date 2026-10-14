import { Menu, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, NavLink, Outlet, ScrollRestoration, useLocation } from 'react-router'

import { Logo } from '@/components/layout/logo'
import { PreferencesMenu } from '@/components/layout/preferences-menu'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/stores/auth-store'

const NAV = [
  { to: '/how-it-works', key: 'site.nav.howItWorks' },
  { to: '/pricing', key: 'site.nav.pricing' },
  { to: '/trust', key: 'site.nav.trust' },
  { to: '/contact', key: 'site.nav.contact' },
] as const

function AuthButtons({ className }: { className?: string }) {
  const { t } = useTranslation()
  const status = useAuthStore((s) => s.status)
  if (status === 'authenticated') {
    return (
      <Button asChild className={className}>
        <Link to="/app">{t('site.nav.openApp')}</Link>
      </Button>
    )
  }
  return (
    <>
      <Button asChild variant="ghost" className={className}>
        <Link to="/auth/login">{t('site.nav.signIn')}</Link>
      </Button>
      <Button asChild className={className}>
        <Link to="/auth/register">{t('site.nav.getStarted')}</Link>
      </Button>
    </>
  )
}

function Header() {
  const { t } = useTranslation()
  const [scrolled, setScrolled] = useState(false)
  const location = useLocation()
  // The mobile menu remembers the page it was opened on, so navigating closes it.
  const [openOn, setOpenOn] = useState<string | null>(null)
  const open = openOn === location.pathname
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8)
    onScroll()
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  return (
    <header
      className={cn(
        'sticky top-0 z-40 transition-[background-color,border-color,box-shadow] duration-300',
        scrolled || open
          ? 'bg-background/85 border-b shadow-xs backdrop-blur-md'
          : 'border-b border-transparent',
      )}
    >
      <div className="mx-auto flex h-16 max-w-6xl items-center gap-6 px-4 sm:px-6">
        <Link to="/" aria-label={t('site.nav.home')}>
          <Logo />
        </Link>
        <nav className="hidden flex-1 items-center gap-1 md:flex" aria-label="Main">
          {NAV.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) =>
                cn(
                  'rounded-md px-3 py-2 text-sm transition-colors',
                  isActive
                    ? 'text-foreground font-medium'
                    : 'text-muted-foreground hover:text-foreground',
                )
              }
            >
              {t(item.key)}
            </NavLink>
          ))}
        </nav>
        <div className="ms-auto flex items-center gap-2">
          <PreferencesMenu />
          <div className="hidden items-center gap-2 md:flex">
            <AuthButtons />
          </div>
          <Button
            variant="ghost"
            size="icon"
            className="md:hidden"
            aria-label={t('site.nav.menu')}
            aria-expanded={open}
            aria-controls="site-mobile-menu"
            onClick={() => setOpenOn(open ? null : location.pathname)}
          >
            {open ? <X /> : <Menu />}
          </Button>
        </div>
      </div>
      {open && (
        <div id="site-mobile-menu" className="border-t px-4 pt-2 pb-4 md:hidden">
          <nav className="grid gap-1" aria-label="Mobile">
            {NAV.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                className="hover:bg-accent rounded-md px-3 py-2.5 text-sm font-medium"
              >
                {t(item.key)}
              </NavLink>
            ))}
          </nav>
          <div className="mt-3 grid gap-2">
            <AuthButtons className="w-full" />
          </div>
        </div>
      )}
    </header>
  )
}

function Footer() {
  const { t } = useTranslation()
  const columns = [
    {
      title: t('site.footer.product'),
      links: [
        { to: '/how-it-works', label: t('site.nav.howItWorks') },
        { to: '/pricing', label: t('site.nav.pricing') },
        { to: '/trust', label: t('site.footer.security') },
      ],
    },
    {
      title: t('site.footer.company'),
      links: [
        { to: '/trust', label: t('site.nav.trust') },
        { to: '/contact', label: t('site.nav.contact') },
      ],
    },
    {
      title: t('site.footer.legal'),
      links: [
        { to: '/terms', label: t('site.footer.terms') },
        { to: '/privacy', label: t('site.footer.privacy') },
      ],
    },
  ]
  return (
    <footer className="bg-muted/40 border-t px-4 py-14 sm:px-6">
      <div className="mx-auto grid max-w-6xl gap-10 md:grid-cols-[1.4fr_repeat(3,1fr)]">
        <div className="space-y-3">
          <Logo />
          <p className="text-muted-foreground max-w-xs text-sm">{t('site.footer.madeFor')}</p>
        </div>
        {columns.map((column) => (
          <div key={column.title}>
            <h3 className="mb-3 text-sm font-semibold">{column.title}</h3>
            <ul className="space-y-2">
              {column.links.map((link) => (
                <li key={link.to + link.label}>
                  <Link
                    to={link.to}
                    className="text-muted-foreground hover:text-foreground text-sm transition-colors"
                  >
                    {link.label}
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <p className="text-muted-foreground mx-auto mt-12 max-w-6xl border-t pt-6 text-xs">
        {t('site.footer.rights', { year: new Date().getFullYear() })}
      </p>
    </footer>
  )
}

export function SiteLayout() {
  const { t } = useTranslation()
  return (
    <div className="flex min-h-svh flex-col">
      <a
        href="#main"
        className="bg-primary text-primary-foreground sr-only z-50 rounded-md px-3 py-2 focus:not-sr-only focus:fixed focus:start-4 focus:top-4"
      >
        {t('site.nav.skipToContent')}
      </a>
      <Header />
      <main id="main" className="flex-1 overflow-x-clip">
        <Outlet />
      </main>
      <Footer />
      <ScrollRestoration />
    </div>
  )
}
