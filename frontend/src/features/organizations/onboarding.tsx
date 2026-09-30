import { Building2 } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { AuthLayout } from '@/components/layout/auth-layout'

import { CreateOrganizationForm } from './create-organization-dialog'

/** Shown after sign-up until the user belongs to at least one organization. */
export function OrganizationOnboarding() {
  const { t } = useTranslation()
  return (
    <AuthLayout title={t('orgs.createFirstTitle')} subtitle={t('orgs.createFirstDescription')}>
      <div className="mb-4 flex justify-center">
        <div className="bg-accent text-accent-foreground flex size-10 items-center justify-center rounded-full">
          <Building2 className="size-5" aria-hidden />
        </div>
      </div>
      <CreateOrganizationForm />
    </AuthLayout>
  )
}
