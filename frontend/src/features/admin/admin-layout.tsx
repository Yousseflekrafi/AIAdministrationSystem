import {
  Coins,
  Archive,
  ArrowLeft,
  Bot,
  Building2,
  Code2,
  Gauge,
  Inbox,
  MessageSquareHeart,
  MessagesSquare,
  ScrollText,
  Server,
  ShieldAlert,
  Users,
} from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, Navigate, NavLink, Outlet } from 'react-router'

import { Logo } from '@/components/layout/logo'
import { MobileNav } from '@/components/layout/mobile-nav'
import { PreferencesMenu } from '@/components/layout/preferences-menu'
import { SidebarToggle } from '@/components/layout/sidebar-toggle'
import { UserMenu } from '@/components/layout/user-menu'
import { Badge, EmptyState } from '@/components/ui/misc'
import { IdleWatcher } from '@/features/auth/idle-watcher'
import { useUnreadMessages } from '@/features/messages/api'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/stores/auth-store'
import { useUiStore } from '@/stores/ui-store'

import { useAdminReviews } from '@/features/reviews/api'

import { useAdminMe, useAIReviewStats, useInboxStats } from './api'

const NAV: {
  to: string
  key: string
  icon: typeof Gauge
  end?: boolean
  permission?: string
}[] = [
  { to: '/admin', key: 'admin.overview', icon: Gauge, end: true },
  { to: '/admin/organizations', key: 'admin.organizations', icon: Building2 },
  { to: '/admin/users', key: 'admin.users', icon: Users },
  { to: '/admin/messages', key: 'nav.messages', icon: MessagesSquare },
  { to: '/admin/inbox', key: 'inbox.nav', icon: Inbox, permission: 'platform.contact.manage' },
  { to: '/admin/ai', key: 'aiReview.nav', icon: Bot, permission: 'platform.ai.review' },
  {
    to: '/admin/ai-costs',
    key: 'aiCosts.nav',
    icon: Coins,
    permission: 'platform.billing.read',
  },
  {
    to: '/admin/embeds',
    key: 'billing.nav',
    icon: Code2,
    permission: 'platform.billing.read',
  },
  {
    to: '/admin/reviews',
    key: 'reviews.nav',
    icon: MessageSquareHeart,
    permission: 'platform.reviews.manage',
  },
  {
    to: '/admin/archive',
    key: 'archive.nav',
    icon: Archive,
    permission: 'platform.documents.manage',
  },
  { to: '/admin/audit', key: 'admin.audit', icon: ScrollText },
  { to: '/admin/system', key: 'admin.system', icon: Server },
]

type Counter = { value: number; tone: 'primary' | 'warning' | 'destructive'; label?: string }

const TONES: Record<Counter['tone'], string> = {
  primary: 'bg-primary text-primary-foreground',
  warning: 'bg-warning text-foreground',
  destructive: 'bg-destructive text-destructive-foreground',
}

/** Back-office navigation: icons only when collapsed (desktop), full in the mobile drawer. */
function AdminSidebar({
  permissions,
  counters,
  collapsed,
  onNavigate,
}: {
  permissions: string[]
  counters: Record<string, Counter | undefined>
  collapsed: boolean
  onNavigate?: () => void
}) {
  const { t } = useTranslation()
  return (
    <aside
      className={cn(
        'bg-sidebar flex h-full flex-col border-e transition-[width] duration-200',
        collapsed ? 'w-16' : 'w-64 md:w-60',
      )}
    >
      <div className="flex h-14 items-center gap-2 px-4">
        <Logo withText={!collapsed} />
        {!collapsed && <Badge tone="primary">{t('admin.title')}</Badge>}
      </div>
      <nav className="flex-1 space-y-0.5 overflow-y-auto px-3 py-2" aria-label={t('admin.title')}>
        {NAV.filter((item) => !item.permission || permissions.includes(item.permission)).map(
          (item) => {
            const counter = counters[item.to]
            const count = counter && counter.value > 0 ? counter : null
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                onClick={onNavigate}
                title={collapsed ? t(item.key) : undefined}
                className={({ isActive }) =>
                  cn(
                    'relative flex h-9 items-center gap-2.5 rounded-md px-2 text-sm transition-colors md:h-8',
                    collapsed && 'justify-center',
                    isActive
                      ? 'bg-accent text-accent-foreground font-medium'
                      : 'text-muted-foreground hover:bg-accent/60 hover:text-foreground',
                  )
                }
              >
                <item.icon className="size-4 shrink-0" aria-hidden />
                {!collapsed && <span className="flex-1 truncate">{t(item.key)}</span>}
                {count &&
                  (collapsed ? (
                    <span
                      className={cn(
                        'absolute end-1.5 top-1 size-2 rounded-full',
                        TONES[count.tone],
                      )}
                      aria-label={String(count.value)}
                    />
                  ) : (
                    <span
                      className={cn(
                        'min-w-5 rounded-full px-1.5 text-center text-[11px] leading-5 font-medium',
                        TONES[count.tone],
                      )}
                      title={count.label}
                    >
                      {count.value > 99 ? '99+' : count.value}
                    </span>
                  ))}
              </NavLink>
            )
          },
        )}
      </nav>
      <div className="border-t p-3">
        <Link
          to="/app"
          onClick={onNavigate}
          title={collapsed ? t('admin.backToApp') : undefined}
          className={cn(
            'text-muted-foreground hover:text-foreground flex h-8 items-center gap-2 px-2 text-sm',
            collapsed && 'justify-center',
          )}
        >
          <ArrowLeft className="size-4 shrink-0 rtl:rotate-180" />
          {!collapsed && t('admin.backToApp')}
        </Link>
      </div>
    </aside>
  )
}

/** The AAP back office. UX guard only: every /admin API call is authorized server-side. */
export function AdminLayout() {
  const { t } = useTranslation()
  const user = useAuthStore((s) => s.user)
  const collapsed = useUiStore((s) => s.sidebarCollapsed)
  const [mobileNavOpen, setMobileNavOpen] = useState(false)
  const unread = useUnreadMessages().data?.count ?? 0
  const me = useAdminMe(Boolean(user?.platform_role))
  const permissions = me.data?.permissions ?? []
  const canInbox = permissions.includes('platform.contact.manage')
  const inboxUnread = useInboxStats(canInbox).data?.unread ?? 0
  const canReviewAI = permissions.includes('platform.ai.review')
  const aiStats = useAIReviewStats(canReviewAI).data
  const canModerate = permissions.includes('platform.reviews.manage')
  const pendingReviews = useAdminReviews('pending', canModerate).data?.length ?? 0
  if (!user) return <Navigate to="/auth/login" replace />
  if (!user.platform_role) {
    return (
      <div className="flex min-h-svh items-center justify-center p-6">
        <EmptyState
          icon={<ShieldAlert />}
          title={t('admin.noAccess')}
          action={
            <Link className="text-primary text-sm hover:underline" to="/app">
              {t('admin.backToApp')}
            </Link>
          }
        />
      </div>
    )
  }
  const counters: Record<string, Counter | undefined> = {
    '/admin/inbox': { value: inboxUnread, tone: 'warning' },
    '/admin/ai': {
      value: aiStats?.open_reviews ?? 0,
      tone: (aiStats?.critical_open ?? 0) > 0 ? 'destructive' : 'warning',
      label: t('aiReview.kpi.open'),
    },
    '/admin/reviews': { value: pendingReviews, tone: 'warning' },
    '/admin/messages': { value: unread, tone: 'primary' },
  }
  return (
    <div className="flex h-svh overflow-hidden">
      <div className="hidden md:block">
        <AdminSidebar permissions={permissions} counters={counters} collapsed={collapsed} />
      </div>
      <IdleWatcher />
      <MobileNav open={mobileNavOpen} onOpenChange={setMobileNavOpen} title={t('admin.title')}>
        <AdminSidebar
          permissions={permissions}
          counters={counters}
          collapsed={false}
          onNavigate={() => setMobileNavOpen(false)}
        />
      </MobileNav>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 items-center gap-2 border-b px-2 sm:gap-3 sm:px-4">
          <SidebarToggle onOpenMobile={() => setMobileNavOpen(true)} />
          <span className="text-muted-foreground hidden truncate text-sm lg:block">
            {t('admin.subtitle')}
          </span>
          <div className="ms-auto flex shrink-0 items-center gap-1 sm:gap-2">
            <Badge className="hidden sm:inline-flex">
              {t(`admin.roles.${user.platform_role}`)}
            </Badge>
            <PreferencesMenu />
            <UserMenu />
          </div>
        </header>
        <main className="flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-[1680px] px-4 py-6 sm:px-6 sm:py-8 lg:px-8">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  )
}
