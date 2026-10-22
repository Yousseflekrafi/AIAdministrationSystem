import { useTranslation } from 'react-i18next'
import { NavLink } from 'react-router'

import { useApprovalSummary } from '@/features/approvals/api'
import { useUnreadMessages } from '@/features/messages/api'
import { useActiveOrganization } from '@/features/organizations/api'
import { cn } from '@/lib/utils'
import { useUiStore } from '@/stores/ui-store'

import { Logo } from './logo'
import { NAV_SECTIONS } from './nav-items'
import { OrgSwitcher } from './org-switcher'

/**
 * The company app's navigation. Collapsed (icons only) on desktop when the user toggles
 * it from the top bar; always expanded inside the mobile drawer (``expanded``).
 */
export function Sidebar({ onNavigate, expanded }: { onNavigate?: () => void; expanded?: boolean }) {
  const { t } = useTranslation()
  const collapsed = useUiStore((s) => s.sidebarCollapsed) && !expanded
  const { organization } = useActiveOrganization()
  const permissions = organization?.permissions ?? []
  const counts = {
    unread: useUnreadMessages().data?.count ?? 0,
    approvals: useApprovalSummary().data?.waiting_for_me ?? 0,
  }

  return (
    <aside
      className={cn(
        'bg-sidebar flex h-full flex-col border-e transition-[width] duration-200',
        collapsed ? 'w-16' : 'w-64 md:w-60',
      )}
    >
      <div className="flex h-14 items-center px-4">
        <Logo withText={!collapsed} />
      </div>
      <div className="px-3 pb-2">
        <OrgSwitcher compact={collapsed} />
      </div>
      <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-2" aria-label="Main">
        {NAV_SECTIONS.map((section, index) => {
          const items = section.items.filter(
            (item) => !item.permission || permissions.includes(item.permission),
          )
          if (items.length === 0) return null
          return (
            <div key={section.titleKey ?? index} className="space-y-0.5">
              {section.titleKey && !collapsed && (
                <p className="text-muted-foreground px-2 pb-1 text-xs font-medium">
                  {t(section.titleKey)}
                </p>
              )}
              {items.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.to === '/app'}
                  onClick={onNavigate}
                  title={collapsed ? t(item.labelKey) : undefined}
                  className={({ isActive }) =>
                    cn(
                      'relative flex h-9 items-center gap-2.5 rounded-md px-2 text-sm transition-colors md:h-8',
                      collapsed && 'justify-center',
                      isActive
                        ? 'bg-accent text-accent-foreground font-medium'
                        : 'text-muted-foreground hover:bg-accent/60 hover:text-foreground',
                      item.plannedPhase && 'opacity-70',
                    )
                  }
                >
                  <item.icon className="size-4 shrink-0" aria-hidden />
                  {!collapsed && <span className="flex-1 truncate">{t(item.labelKey)}</span>}
                  {item.badge &&
                    counts[item.badge] > 0 &&
                    (collapsed ? (
                      <span
                        className="bg-primary absolute end-1.5 top-1 size-2 rounded-full"
                        aria-label={String(counts[item.badge])}
                      />
                    ) : (
                      <span className="bg-primary text-primary-foreground min-w-5 rounded-full px-1.5 text-center text-[11px] leading-5 font-medium">
                        {counts[item.badge] > 99 ? '99+' : counts[item.badge]}
                      </span>
                    ))}
                  {!collapsed && item.plannedPhase && (
                    <span className="text-muted-foreground rounded border px-1 text-[10px] leading-4">
                      {t('common.comingSoon')}
                    </span>
                  )}
                </NavLink>
              ))}
            </div>
          )
        })}
      </nav>
    </aside>
  )
}
