import { create } from 'zustand'
import { persist } from 'zustand/middleware'

export type Theme = 'light' | 'dark' | 'system'

interface UiState {
  theme: Theme
  sidebarCollapsed: boolean
  activeOrganizationId: string | null
  commandPaletteOpen: boolean
  setTheme: (theme: Theme) => void
  toggleSidebar: () => void
  setActiveOrganization: (id: string | null) => void
  setCommandPaletteOpen: (open: boolean) => void
}

export const useUiStore = create<UiState>()(
  persist(
    (set) => ({
      theme: 'system',
      sidebarCollapsed: false,
      activeOrganizationId: null,
      commandPaletteOpen: false,
      setTheme: (theme) => set({ theme }),
      toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
      setActiveOrganization: (activeOrganizationId) => set({ activeOrganizationId }),
      setCommandPaletteOpen: (commandPaletteOpen) => set({ commandPaletteOpen }),
    }),
    {
      name: 'aap-ui',
      // Only preferences are persisted; nothing sensitive is stored in the browser.
      partialize: ({ theme, sidebarCollapsed, activeOrganizationId }) => ({
        theme,
        sidebarCollapsed,
        activeOrganizationId,
      }),
    },
  ),
)
