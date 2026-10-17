import {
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
import { useTranslation } from 'react-i18next'
import { Link, Navigate, NavLink, Outlet } from 'react-router'

import { Logo } from '@/components/layout/logo'
import { PreferencesMenu } from '@/components/layout/preferences-menu'
import { UserMenu } from '@/components/layout/user-menu'
import { Badge, EmptyState } from '@/components/ui/misc'
import { useUnreadMessages } from '@/features/messages/api'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/stores/auth-store'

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

/** The AAP back office. UX guard only: every /admin API call is authorized server-side. */
export function AdminLayout() {
  const { t } = useTranslation()
  const user = useAuthStore((s) => s.user)
  const unread = useUnreadMessages().data?.count ?? 0
  const me = useAdminMe(Boolean(user?.platform_role))
  const canInbox = me.data?.permissions.includes('platform.contact.manage') ?? false
  const inboxUnread = useInboxStats(canInbox).data?.unread ?? 0
  const canReviewAI = me.data?.permissions.includes('platform.ai.review') ?? false
  const aiStats = useAIReviewStats(canReviewAI).data
  const canModerate = me.data?.permissions.includes('platform.reviews.manage') ?? false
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
  return (
    <div className="flex h-svh overflow-hidden">
      <aside className="bg-sidebar hidden w-60 flex-col border-e md:flex">
        <div className="flex h-14 items-center gap-2 px-4">
          <Logo />
          <Badge tone="primary">{t('admin.title')}</Badge>
        </div>
        <nav className="flex-1 space-y-0.5 px-3 py-2" aria-label={t('admin.title')}>
          {NAV.filter(
            (item) => !item.permission || me.data?.permissions.includes(item.permission),
          ).map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) =>
                cn(
                  'flex h-8 items-center gap-2.5 rounded-md px-2 text-sm transition-colors',
                  isActive
                    ? 'bg-accent text-accent-foreground font-medium'
                    : 'text-muted-foreground hover:bg-accent/60 hover:text-foreground',
                )
              }
            >
              <item.icon className="size-4" aria-hidden />{' '}
              <span className="flex-1">{t(item.key)}</span>
              {item.to === '/admin/inbox' && inboxUnread > 0 && (
                <span className="bg-warning text-foreground min-w-5 rounded-full px-1.5 text-center text-[11px] leading-5 font-medium">
                  {inboxUnread > 99 ? '99+' : inboxUnread}
                </span>
              )}
              {item.to === '/admin/ai' && (aiStats?.open_reviews ?? 0) > 0 && (
                <span
                  className={cn(
                    'min-w-5 rounded-full px-1.5 text-center text-[11px] leading-5 font-medium',
                    (aiStats?.critical_open ?? 0) > 0
                      ? 'bg-destructive text-destructive-foreground'
                      : 'bg-warning text-foreground',
                  )}
                  title={t('aiReview.kpi.open')}
                >
                  {(aiStats?.open_reviews ?? 0) > 99 ? '99+' : aiStats?.open_reviews}
                </span>
              )}
              {item.to === '/admin/reviews' && pendingReviews > 0 && (
                <span className="bg-warning text-foreground min-w-5 rounded-full px-1.5 text-center text-[11px] leading-5 font-medium">
                  {pendingReviews}
                </span>
              )}
              {item.to === '/admin/messages' && unread > 0 && (
                <span className="bg-primary text-primary-foreground min-w-5 rounded-full px-1.5 text-center text-[11px] leading-5 font-medium">
                  {unread > 99 ? '99+' : unread}
                </span>
              )}
            </NavLink>
          ))}
        </nav>
        <div className="border-t p-3">
          <Link
            to="/app"
            className="text-muted-foreground hover:text-foreground flex h-8 items-center gap-2 px-2 text-sm"
          >
            <ArrowLeft className="size-4 rtl:rotate-180" /> {t('admin.backToApp')}
          </Link>
        </div>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 items-center gap-3 border-b px-4">
          <div className="flex gap-1 overflow-x-auto md:hidden">
            {NAV.filter(
              (item) => !item.permission || me.data?.permissions.includes(item.permission),
            ).map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className="hover:bg-accent rounded-md p-2"
                aria-label={t(item.key)}
              >
                <item.icon className="size-4" />
              </NavLink>
            ))}
          </div>
          <span className="text-muted-foreground hidden text-sm md:block">
            {t('admin.subtitle')}
          </span>
          <div className="ms-auto flex items-center gap-2">
            <Badge>{t(`admin.roles.${user.platform_role}`)}</Badge>
            <PreferencesMenu />
            <UserMenu />
          </div>
        </header>
        <main className="flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-[1680px] px-4 py-8 sm:px-6 lg:px-8">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  )
}
