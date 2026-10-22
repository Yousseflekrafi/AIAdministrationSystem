import {
  Activity,
  AppWindow,
  BarChart3,
  ClipboardCheck,
  Database,
  FileText,
  FolderKanban,
  Gauge,
  LayoutDashboard,
  MessagesSquare,
  type LucideIcon,
  ScrollText,
  Settings2,
  Sparkles,
  UserCircle,
  Users,
} from 'lucide-react'

export interface NavItem {
  to: string
  labelKey: string
  icon: LucideIcon
  /** Not built yet: rendered with a "soon" marker and routed to a placeholder that says so. */
  plannedPhase?: string
  permission?: string
  /** Shows a count: unread messages, or changes waiting for my approval. */
  badge?: 'unread' | 'approvals'
}

export interface NavSection {
  titleKey?: string
  items: NavItem[]
}

export const NAV_SECTIONS: NavSection[] = [
  {
    items: [
      { to: '/app', labelKey: 'nav.overview', icon: LayoutDashboard },
      { to: '/app/projects', labelKey: 'nav.projects', icon: FolderKanban },
      { to: '/app/messages', labelKey: 'nav.messages', icon: MessagesSquare, badge: 'unread' },
      { to: '/app/data', labelKey: 'nav.data', icon: Database },
      { to: '/app/analytics', labelKey: 'nav.analytics', icon: BarChart3 },
      { to: '/app/ai', labelKey: 'nav.ask', icon: Sparkles },
      { to: '/app/documents', labelKey: 'nav.documents', icon: FileText },
      { to: '/app/approvals', labelKey: 'nav.approvals', icon: ClipboardCheck, badge: 'approvals' },
      {
        to: '/app/configuration',
        labelKey: 'nav.configuration',
        icon: Settings2,
        permission: 'resource.configure',
      },
    ],
  },
  {
    titleKey: 'nav.security',
    items: [
      {
        to: '/app/security/monitoring',
        labelKey: 'nav.monitoring',
        icon: Activity,
        permission: 'monitoring.read',
      },
      {
        to: '/app/security/audit-logs',
        labelKey: 'nav.auditLogs',
        icon: ScrollText,
        permission: 'audit.read',
      },
    ],
  },
  {
    titleKey: 'nav.settings',
    items: [
      { to: '/app/settings/team', labelKey: 'nav.team', icon: Users },
      { to: '/app/settings/account', labelKey: 'nav.account', icon: UserCircle },
      { to: '/app/settings/plan', labelKey: 'nav.plan', icon: Gauge },
      {
        to: '/app/settings/embed',
        labelKey: 'nav.embed',
        icon: AppWindow,
        permission: 'embed.manage',
      },
    ],
  },
]
