import { useEffect } from 'react'

import { useUiStore } from '@/stores/ui-store'

/** Global Ctrl+K / Cmd+K shortcut. */
export function useCommandPaletteShortcut(): void {
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key.toLowerCase() === 'k' && (event.metaKey || event.ctrlKey)) {
        event.preventDefault()
        const { commandPaletteOpen, setCommandPaletteOpen } = useUiStore.getState()
        setCommandPaletteOpen(!commandPaletteOpen)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [])
}
