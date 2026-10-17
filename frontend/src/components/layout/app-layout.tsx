import * as DialogPrimitive from '@radix-ui/react-dialog'
import { Loader2 } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Navigate, Outlet } from 'react-router'

import { EmailVerificationBanner } from '@/features/auth/email-verification-banner'
import { useActiveOrganization } from '@/features/organizations/api'
import { OrganizationAlertBanner } from '@/features/organizations/alert-banner'
import { OrganizationOnboarding } from '@/features/organizations/onboarding'
import { CreateProjectDialog } from '@/features/projects/create-project-dialog'
import { useAuthStore } from '@/stores/auth-store'

import { CommandPalette } from './command-palette'
import { Sidebar } from './sidebar'
import { Topbar } from './topbar'
import { useCommandPaletteShortcut } from './use-command-palette-shortcut'

export function AppLayout() {
  const { t } = useTranslation()
  const { organization, isLoading } = useActiveOrganization()
  const user = useAuthStore((s) => s.user)
  const [mobileNavOpen, setMobileNavOpen] = useState(false)
  const [creatingProject, setCreatingProject] = useState(false)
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
      <DialogPrimitive.Root open={mobileNavOpen} onOpenChange={setMobileNavOpen}>
        <DialogPrimitive.Portal>
          <DialogPrimitive.Overlay className="fixed inset-0 z-40 bg-black/40 md:hidden" />
          <DialogPrimitive.Content
            className="fixed inset-y-0 start-0 z-50 md:hidden"
            aria-describedby={undefined}
          >
            <DialogPrimitive.Title className="sr-only">{t('nav.overview')}</DialogPrimitive.Title>
            <Sidebar onNavigate={() => setMobileNavOpen(false)} />
          </DialogPrimitive.Content>
        </DialogPrimitive.Portal>
      </DialogPrimitive.Root>

      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar onOpenMobileNav={() => setMobileNavOpen(true)} />
        <EmailVerificationBanner />
        <OrganizationAlertBanner organizationId={organization.id} />
        <main className="flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-[1680px] px-4 py-8 sm:px-6 lg:px-8">
            <Outlet />
          </div>
        </main>
      </div>

      <CommandPalette onCreateProject={() => setCreatingProject(true)} />
      <CreateProjectDialog
        organizationId={organization.id}
        open={creatingProject}
        onOpenChange={setCreatingProject}
      />
    </div>
  )
}
