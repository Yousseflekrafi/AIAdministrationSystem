import { Loader2 } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Navigate, Outlet, useLocation } from 'react-router'

import { EmailVerificationBanner } from '@/features/auth/email-verification-banner'
import { IdleWatcher } from '@/features/auth/idle-watcher'
import { TwoFactorRequired } from '@/features/auth/two-factor-required'
import { useActiveOrganization } from '@/features/organizations/api'
import { OrganizationAlertBanner } from '@/features/organizations/alert-banner'
import { OrganizationOnboarding } from '@/features/organizations/onboarding'
import { CreateProjectDialog } from '@/features/projects/create-project-dialog'
import { useAuthStore } from '@/stores/auth-store'

import { CommandPalette } from './command-palette'
import { MobileNav } from './mobile-nav'
import { Sidebar } from './sidebar'
import { Topbar } from './topbar'
import { useCommandPaletteShortcut } from './use-command-palette-shortcut'

export function AppLayout() {
  const { t } = useTranslation()
  const { organization, isLoading } = useActiveOrganization()
  const user = useAuthStore((s) => s.user)
  const [mobileNavOpen, setMobileNavOpen] = useState(false)
  const [creatingProject, setCreatingProject] = useState(false)
  const { pathname } = useLocation()
  useCommandPaletteShortcut()

  if (isLoading) {
    return (
      <div className="flex min-h-svh items-center justify-center">
        <Loader2
          className="text-muted-foreground size-6 animate-spin"
          aria-label={t('common.loading')}
        />
      </div>
    )
  }
  if (!organization) {
    // Platform staff without a company of their own land in the back office.
    if (user?.platform_role) return <Navigate to="/admin" replace />
    return <OrganizationOnboarding />
  }

  return (
    <div className="flex h-svh overflow-hidden">
      <div className="hidden md:block">
        <Sidebar />
      </div>
      <MobileNav open={mobileNavOpen} onOpenChange={setMobileNavOpen} title={t('nav.menu')}>
        <Sidebar expanded onNavigate={() => setMobileNavOpen(false)} />
      </MobileNav>

      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar onOpenMobileNav={() => setMobileNavOpen(true)} />
        <EmailVerificationBanner />
        <OrganizationAlertBanner organizationId={organization.id} />
        <main className="flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-[1680px] px-4 py-6 sm:px-6 sm:py-8 lg:px-8">
            {organization.require_two_factor &&
            !user?.two_factor_enabled &&
            pathname !== '/app/settings/account' ? (
              <TwoFactorRequired organizationName={organization.name} />
            ) : (
              <Outlet />
            )}
          </div>
        </main>
      </div>

      <IdleWatcher />
      <CommandPalette onCreateProject={() => setCreatingProject(true)} />
      <CreateProjectDialog
        organizationId={organization.id}
        open={creatingProject}
        onOpenChange={setCreatingProject}
      />
    </div>
  )
}
