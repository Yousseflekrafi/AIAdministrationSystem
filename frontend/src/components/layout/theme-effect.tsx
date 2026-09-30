import { useEffect } from 'react'

import { useUiStore } from '@/stores/ui-store'

/** Applies light/dark/system theme to <html> and follows OS changes in "system" mode. */
export function ThemeEffect() {
  const theme = useUiStore((s) => s.theme)
  useEffect(() => {
    const media = window.matchMedia('(prefers-color-scheme: dark)')
    const apply = () => {
      const dark = theme === 'dark' || (theme === 'system' && media.matches)
      document.documentElement.classList.toggle('dark', dark)
    }
    apply()
    media.addEventListener('change', apply)
    return () => media.removeEventListener('change', apply)
  }, [theme])
  return null
}
