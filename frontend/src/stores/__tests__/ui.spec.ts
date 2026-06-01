import { describe, it, expect, beforeEach } from 'vitest'
import { setActivePinia, createPinia } from 'pinia'
import { nextTick } from 'vue'
import { useUiStore } from '../ui'

describe('ui store', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
  })

  describe('initial state', () => {
    it('should default to dock nav mode', () => {
      const store = useUiStore()
      expect(store.navMode).toBe('dock')
    })

    it('should default to light theme', () => {
      const store = useUiStore()
      expect(store.theme).toBe('light')
    })

    it('should have all overlays closed', () => {
      const store = useUiStore()
      expect(store.composeOpen).toBe(false)
      expect(store.commandPaletteOpen).toBe(false)
      expect(store.profileDropdownOpen).toBe(false)
      expect(store.shortcutsHelpOpen).toBe(false)
    })
  })

  describe('theme toggle', () => {
    it('should toggle between light and dark', () => {
      const store = useUiStore()
      expect(store.theme).toBe('light')
      store.toggleTheme()
      expect(store.theme).toBe('dark')
      store.toggleTheme()
      expect(store.theme).toBe('light')
    })

    it('should persist theme to localStorage', async () => {
      const store = useUiStore()
      store.toggleTheme()
      await nextTick()
      expect(localStorage.getItem('kb-theme')).toBe('dark')
    })
  })

  describe('nav mode toggle', () => {
    it('should toggle between dock and sidebar', () => {
      const store = useUiStore()
      expect(store.navMode).toBe('dock')
      store.toggleNavMode()
      expect(store.navMode).toBe('sidebar')
      store.toggleNavMode()
      expect(store.navMode).toBe('dock')
    })

    it('should persist nav mode to localStorage', async () => {
      const store = useUiStore()
      store.toggleNavMode()
      await nextTick()
      expect(localStorage.getItem('kb-nav-mode')).toBe('sidebar')
    })
  })

  describe('compose', () => {
    it('should toggle compose open/close', () => {
      const store = useUiStore()
      store.toggleCompose()
      expect(store.composeOpen).toBe(true)
      store.toggleCompose()
      expect(store.composeOpen).toBe(false)
    })

    it('should clear composePrefill when toggling off', () => {
      const store = useUiStore()
      store.openComposeWith({ to: 'test@example.com', subject: 'Hi' })
      expect(store.composeOpen).toBe(true)
      expect(store.composePrefill).not.toBeNull()

      store.toggleCompose()
      expect(store.composeOpen).toBe(false)
      expect(store.composePrefill).toBeNull()
    })

    it('should set prefill with openComposeWith', () => {
      const store = useUiStore()
      store.openComposeWith({
        to: 'test@example.com',
        subject: 'Test Subject',
        body: 'Hello!',
        inReplyToId: 'msg-123',
      })
      expect(store.composeOpen).toBe(true)
      expect(store.composePrefill).toEqual({
        to: 'test@example.com',
        subject: 'Test Subject',
        body: 'Hello!',
        inReplyToId: 'msg-123',
      })
    })
  })

  describe('command palette', () => {
    it('should toggle command palette', () => {
      const store = useUiStore()
      store.toggleCommandPalette()
      expect(store.commandPaletteOpen).toBe(true)
      store.toggleCommandPalette()
      expect(store.commandPaletteOpen).toBe(false)
    })
  })

  describe('shortcuts help', () => {
    it('should toggle shortcuts help', () => {
      const store = useUiStore()
      store.toggleShortcutsHelp()
      expect(store.shortcutsHelpOpen).toBe(true)
      store.toggleShortcutsHelp()
      expect(store.shortcutsHelpOpen).toBe(false)
    })
  })

  describe('closeAllOverlays', () => {
    it('should close all open overlays', () => {
      const store = useUiStore()
      store.composeOpen = true
      store.commandPaletteOpen = true
      store.profileDropdownOpen = true
      store.shortcutsHelpOpen = true
      store.composePrefill = { to: 'a@b.c' }

      store.closeAllOverlays()

      expect(store.composeOpen).toBe(false)
      expect(store.commandPaletteOpen).toBe(false)
      expect(store.profileDropdownOpen).toBe(false)
      expect(store.shortcutsHelpOpen).toBe(false)
      expect(store.composePrefill).toBeNull()
    })
  })

  describe('localStorage restore', () => {
    it('should restore theme from localStorage', () => {
      localStorage.setItem('kb-theme', 'dark')
      setActivePinia(createPinia())
      const store = useUiStore()
      expect(store.theme).toBe('dark')
    })

    it('should restore nav mode from localStorage', () => {
      localStorage.setItem('kb-nav-mode', 'sidebar')
      setActivePinia(createPinia())
      const store = useUiStore()
      expect(store.navMode).toBe('sidebar')
    })
  })
})
