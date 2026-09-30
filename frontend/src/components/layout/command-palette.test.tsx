import { act, renderHook } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { useUiStore } from '@/stores/ui-store'

import { useCommandPaletteShortcut } from './use-command-palette-shortcut'

function press(init: KeyboardEventInit) {
  act(() => {
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ...init }))
  })
}

describe('command palette shortcut', () => {
  it('toggles with Ctrl+K and Cmd+K', () => {
    useUiStore.setState({ commandPaletteOpen: false })
    renderHook(() => useCommandPaletteShortcut())
    press({ ctrlKey: true })
    expect(useUiStore.getState().commandPaletteOpen).toBe(true)
    press({ metaKey: true })
    expect(useUiStore.getState().commandPaletteOpen).toBe(false)
  })

  it('ignores plain K', () => {
    useUiStore.setState({ commandPaletteOpen: false })
    renderHook(() => useCommandPaletteShortcut())
    press({})
    expect(useUiStore.getState().commandPaletteOpen).toBe(false)
  })
})
