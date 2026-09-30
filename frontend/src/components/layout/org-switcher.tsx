import { Check, ChevronsUpDown, Plus } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Avatar } from '@/components/ui/misc'
import { useActiveOrganization } from '@/features/organizations/api'
import { CreateOrganizationDialog } from '@/features/organizations/create-organization-dialog'
import { initials } from '@/lib/utils'
import { useUiStore } from '@/stores/ui-store'

export function OrgSwitcher({ compact = false }: { compact?: boolean }) {
  const { t } = useTranslation()
  const { organization, organizations } = useActiveOrganization()
  const setActive = useUiStore((s) => s.setActiveOrganization)
  const [creating, setCreating] = useState(false)

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger
          className="hover:bg-accent flex w-full items-center gap-2 rounded-md p-1.5 text-start text-sm transition-colors"
          aria-label={t('orgs.switch')}
        >
          <Avatar label={initials(organization?.name ?? '?')} className="size-7 rounded-md" />
          {!compact && (
            <>
              <span className="min-w-0 flex-1">
                <span className="block truncate font-medium">{organization?.name}</span>
                {organization && (
                  <span className="text-muted-foreground block text-xs">
                    {t(`roles.${organization.role}`)}
                  </span>
                )}
              </span>
              <ChevronsUpDown className="text-muted-foreground size-4" aria-hidden />
            </>
          )}
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" className="w-60">
          <DropdownMenuLabel>{t('orgs.switch')}</DropdownMenuLabel>
          {organizations.map((org) => (
            <DropdownMenuItem key={org.id} onSelect={() => setActive(org.id)}>
              <Avatar label={initials(org.name)} className="size-5 rounded text-[10px]" />
              <span className="flex-1 truncate">{org.name}</span>
              {org.id === organization?.id && <Check />}
            </DropdownMenuItem>
          ))}
          <DropdownMenuSeparator />
          <DropdownMenuItem onSelect={() => setCreating(true)}>
            <Plus /> {t('orgs.create')}
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      <CreateOrganizationDialog open={creating} onOpenChange={setCreating} />
    </>
  )
}
