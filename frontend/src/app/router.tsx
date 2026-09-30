import { Navigate, type RouteObject } from 'react-router'

import { AppLayout } from '@/components/layout/app-layout'
import { ComingSoon } from '@/components/layout/coming-soon'
import { ForgotPasswordPage } from '@/features/auth/forgot-password-page'
import { LoginPage } from '@/features/auth/login-page'
import { RegisterPage } from '@/features/auth/register-page'
import { ResetPasswordPage } from '@/features/auth/reset-password-page'
import { RedirectIfAuthenticated, RequireAuth } from '@/features/auth/route-guards'
import { VerifyEmailPage } from '@/features/auth/verify-email-page'
import { DashboardPage } from '@/features/dashboard/dashboard-page'
import { ProjectOverviewPage } from '@/features/projects/project-overview-page'
import { ProjectsPage } from '@/features/projects/projects-page'
import { AuditLogsPage } from '@/features/security/audit-logs-page'
import { AccountPage } from '@/features/settings/account-page'
import { TeamPage } from '@/features/settings/team-page'
import { NotFoundPage } from '@/pages/not-found-page'

export const routes: RouteObject[] = [
  { path: '/', element: <Navigate to="/app" replace /> },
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
      { index: true, element: <DashboardPage /> },
      { path: 'projects', element: <ProjectsPage /> },
      { path: 'projects/:projectId', element: <ProjectOverviewPage /> },
      { path: 'data', element: <ComingSoon titleKey="nav.data" phase="Phase 3" /> },
      { path: 'analytics', element: <ComingSoon titleKey="nav.analytics" phase="Phase 6" /> },
      { path: 'ai', element: <ComingSoon titleKey="nav.ask" phase="Phase 5" /> },
      {
        path: 'configuration',
        element: <ComingSoon titleKey="nav.configuration" phase="Phase 2" />,
      },
      { path: 'security/audit-logs', element: <AuditLogsPage /> },
      { path: 'settings/team', element: <TeamPage /> },
      { path: 'settings/account', element: <AccountPage /> },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
  { path: '*', element: <NotFoundPage /> },
]
