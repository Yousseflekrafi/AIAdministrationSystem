import { LogOut, ShieldCheck, UserCircle } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Avatar } from '@/components/ui/misc'
import { useLogout } from '@/features/auth/api'
import { initials } from '@/lib/utils'
import { useAuthStore } from '@/stores/auth-store'

export function UserMenu() {
  const { t } = useTranslation()
  const user = useAuthStore((s) => s.user)
  const logout = useLogout()
  const navigate = useNavigate()
  if (!user) return null

  return (
    <DropdownMenu>
      <DropdownMenuTrigger className="rounded-full" aria-label={user.full_name}>
        <Avatar label={initials(user.full_name)} />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-56">
        <DropdownMenuLabel className="text-foreground">
          <span className="block truncate font-medium">{user.full_name}</span>
          <span className="text-muted-foreground block truncate font-normal">{user.email}</span>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        {user.platform_role && (
          <DropdownMenuItem onSelect={() => void navigate('/admin')}>
            <ShieldCheck /> {t('nav.backOffice')}
          </DropdownMenuItem>
        )}
        <DropdownMenuItem onSelect={() => void navigate('/app/settings/account')}>
          <UserCircle /> {t('nav.account')}
        </DropdownMenuItem>
        <DropdownMenuItem
          onSelect={() =>
            logout.mutate(undefined, {
              onSettled: () => void navigate('/auth/login', { replace: true }),
            })
          }
        >
          <LogOut /> {t('auth.signOut')}
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
