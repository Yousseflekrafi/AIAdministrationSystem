import { Menu, Search } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import { Kbd } from '@/components/ui/misc'
import { isMac } from '@/lib/utils'
import { useUiStore } from '@/stores/ui-store'

import { PreferencesMenu } from './preferences-menu'
import { UserMenu } from './user-menu'

export function Topbar({ onOpenMobileNav }: { onOpenMobileNav: () => void }) {
  const { t } = useTranslation()
  const openPalette = useUiStore((s) => s.setCommandPaletteOpen)

  return (
    <header className="bg-background/80 sticky top-0 z-30 flex h-14 items-center gap-3 border-b px-4 backdrop-blur">
      <Button
        variant="ghost"
        size="icon"
        className="md:hidden"
        onClick={onOpenMobileNav}
        aria-label={t('nav.expand')}
      >
        <Menu />
      </Button>
      <button
        type="button"
        onClick={() => openPalette(true)}
        className="text-muted-foreground hover:bg-accent/60 flex h-9 w-full max-w-md items-center gap-2 rounded-md border px-3 text-sm transition-colors"
      >
        <Search className="size-4" aria-hidden />
        <span className="flex-1 truncate text-start">{t('palette.placeholder')}</span>
        <Kbd className="hidden sm:inline-flex">
          {t('palette.shortcut', { key: isMac ? '⌘' : 'Ctrl' })}
        </Kbd>
      </button>
      <div className="ms-auto flex items-center gap-1">
        <PreferencesMenu />
        <UserMenu />
      </div>
    </header>
  )
}
