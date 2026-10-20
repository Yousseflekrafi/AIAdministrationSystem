import { PanelLeftClose, PanelLeftOpen } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import { useUiStore } from '@/stores/ui-store'

/**
 * One button for the sidebar on every screen size: it opens the drawer on phones and
 * tablets, and collapses / expands the sidebar on desktops (remembered per browser).
 */
export function SidebarToggle({ onOpenMobile }: { onOpenMobile: () => void }) {
  const { t } = useTranslation()
  const collapsed = useUiStore((s) => s.sidebarCollapsed)
  const toggle = useUiStore((s) => s.toggleSidebar)
  const label = collapsed ? t('nav.expand') : t('nav.collapse')
  return (
    <>
      <Button
        variant="ghost"
        size="icon"
        className="shrink-0 md:hidden"
        onClick={onOpenMobile}
        aria-label={t('nav.openMenu')}
      >
        <PanelLeftOpen className="rtl:rotate-180" />
      </Button>
      <Button
        variant="ghost"
        size="icon"
        className="hidden shrink-0 md:inline-flex"
        onClick={toggle}
        aria-label={label}
        aria-expanded={!collapsed}
        title={label}
      >
        {collapsed ? (
          <PanelLeftOpen className="rtl:rotate-180" />
        ) : (
          <PanelLeftClose className="rtl:rotate-180" />
        )}
      </Button>
    </>
  )
}
