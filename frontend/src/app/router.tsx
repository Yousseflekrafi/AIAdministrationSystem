import type { ComponentType } from 'react'
import { Navigate, type RouteObject } from 'react-router'

import { AppLayout } from '@/components/layout/app-layout'
import { ForgotPasswordPage } from '@/features/auth/forgot-password-page'
import { LoginPage } from '@/features/auth/login-page'
import { RegisterPage } from '@/features/auth/register-page'
import { ResetPasswordPage } from '@/features/auth/reset-password-page'
import { RedirectIfAuthenticated, RequireAuth } from '@/features/auth/route-guards'
import { VerifyEmailPage } from '@/features/auth/verify-email-page'
import { AdminLayout } from '@/features/admin/admin-layout'
import { ProjectsPage } from '@/features/projects/projects-page'
import { SiteLayout } from '@/features/site/site-layout'
import { AccountPage } from '@/features/settings/account-page'
import { PlanPage } from '@/features/settings/plan-page'
import { TeamPage } from '@/features/settings/team-page'
import { NotFoundPage } from '@/pages/not-found-page'

/** Route-level code splitting: each panel (and the chart library) loads on demand. */
function page<M extends Record<string, unknown>>(load: () => Promise<M>, name: keyof M & string) {
  return async () => ({ Component: (await load())[name] as ComponentType })
}

export const routes: RouteObject[] = [
  {
    path: '/',
    element: <SiteLayout />,
    children: [
      { index: true, lazy: page(() => import('@/features/site/home-page'), 'HomePage') },
      {
        path: 'how-it-works',
        lazy: page(() => import('@/features/site/how-it-works-page'), 'HowItWorksPage'),
      },
      { path: 'pricing', lazy: page(() => import('@/features/site/pricing-page'), 'PricingPage') },
      { path: 'trust', lazy: page(() => import('@/features/site/trust-page'), 'TrustPage') },
      { path: 'contact', lazy: page(() => import('@/features/site/contact-page'), 'ContactPage') },
      { path: 'terms', lazy: page(() => import('@/features/site/legal-page'), 'TermsPage') },
      { path: 'privacy', lazy: page(() => import('@/features/site/legal-page'), 'PrivacyPage') },
    ],
  },
  // Rendered inside a customer's iframe; authenticates with an embed token, not a member session.
  { path: '/embed', lazy: page(() => import('@/features/embed/embed-page'), 'EmbedPage') },
  {
    path: '/auth',
    children: [
      { index: true, element: <Navigate to="/auth/login" replace /> },
      {
        path: 'login',
        element: (
          <RedirectIfAuthenticated>
            <LoginPage />
          </RedirectIfAuthenticated>
        ),
      },
      {
        path: 'register',
        element: (
          <RedirectIfAuthenticated>
            <RegisterPage />
          </RedirectIfAuthenticated>
        ),
      },
      { path: 'forgot-password', element: <ForgotPasswordPage /> },
      { path: 'reset-password', element: <ResetPasswordPage /> },
      { path: 'verify-email', element: <VerifyEmailPage /> },
    ],
  },
  {
    path: '/app',
    element: (
      <RequireAuth>
        <AppLayout />
      </RequireAuth>
    ),
    children: [
      {
        index: true,
        lazy: page(() => import('@/features/dashboard/dashboard-page'), 'DashboardPage'),
      },
      { path: 'projects', element: <ProjectsPage /> },
      {
        path: 'projects/:projectId',
        lazy: page(
          () => import('@/features/projects/project-overview-page'),
          'ProjectOverviewPage',
        ),
      },
      {
        path: 'projects/:projectId/resources/new',
        lazy: page(() => import('@/features/resources/resource-editor-page'), 'ResourceEditorPage'),
      },
      {
        path: 'resources/:resourceId/edit',
        lazy: page(() => import('@/features/resources/resource-editor-page'), 'ResourceEditorPage'),
      },
      {
        path: 'documents',
        lazy: page(() => import('@/features/documents/documents-page'), 'DocumentsPage'),
      },
      {
        path: 'data',
        lazy: page(() => import('@/features/data/data-index-page'), 'DataIndexPage'),
      },
      {
        path: 'data/:resourceId',
        lazy: page(() => import('@/features/data/data-table-page'), 'DataTablePage'),
      },
      {
        path: 'analytics',
        lazy: page(() => import('@/features/analytics/analytics-page'), 'AnalyticsPage'),
      },
      { path: 'ai', lazy: page(() => import('@/features/ai/ai-page'), 'AIPage') },
      {
        path: 'approvals',
        lazy: page(() => import('@/features/approvals/approvals-page'), 'ApprovalsPage'),
      },
      {
        path: 'configuration',
        lazy: page(() => import('@/features/projects/configuration-page'), 'ConfigurationPage'),
      },
      {
        path: 'security/monitoring',
        lazy: page(() => import('@/features/monitoring/monitoring-page'), 'MonitoringPage'),
      },
      {
        path: 'security/audit-logs',
        lazy: page(() => import('@/features/security/audit-logs-page'), 'AuditLogsPage'),
      },
      {
        path: 'messages',
        lazy: page(() => import('@/features/messages/messenger-page'), 'MessengerPage'),
      },
      { path: 'settings/team', element: <TeamPage /> },
      { path: 'settings/account', element: <AccountPage /> },
      { path: 'settings/plan', element: <PlanPage /> },
      {
        path: 'settings/embed',
        lazy: page(() => import('@/features/embed/embed-settings-page'), 'EmbedSettingsPage'),
      },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
  {
    path: '/admin',
    element: (
      <RequireAuth>
        <AdminLayout />
      </RequireAuth>
    ),
    children: [
      {
        index: true,
        lazy: page(() => import('@/features/admin/admin-pages'), 'AdminOverviewPage'),
      },
      {
        path: 'organizations',
        lazy: page(() => import('@/features/admin/admin-pages'), 'AdminOrganizationsPage'),
      },
      {
        path: 'organizations/:organizationId',
        lazy: page(() => import('@/features/admin/admin-pages'), 'AdminOrganizationDetailPage'),
      },
      { path: 'users', lazy: page(() => import('@/features/admin/admin-pages'), 'AdminUsersPage') },
      {
        path: 'users/:userId',
        lazy: page(() => import('@/features/admin/user-detail-page'), 'AdminUserDetailPage'),
      },
      {
        path: 'messages',
        lazy: page(() => import('@/features/messages/messenger-page'), 'MessengerPage'),
      },
      { path: 'inbox', lazy: page(() => import('@/features/admin/inbox-page'), 'InboxPage') },
      { path: 'ai', lazy: page(() => import('@/features/admin/ai-review-page'), 'AIReviewPage') },
      {
        path: 'ai-costs',
        lazy: page(() => import('@/features/admin/ai-costs-page'), 'AICostsPage'),
      },
      {
        path: 'embeds',
        lazy: page(() => import('@/features/admin/embed-billing-page'), 'EmbedBillingPage'),
      },
      {
        path: 'reviews',
        lazy: page(() => import('@/features/reviews/moderation-page'), 'ReviewModerationPage'),
      },
      {
        path: 'archive',
        lazy: page(() => import('@/features/admin/archive-page'), 'ArchivePage'),
      },
      { path: 'audit', lazy: page(() => import('@/features/admin/admin-pages'), 'AdminAuditPage') },
      {
        path: 'system',
        lazy: page(() => import('@/features/admin/admin-pages'), 'AdminSystemPage'),
      },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
  { path: '*', element: <NotFoundPage /> },
]
