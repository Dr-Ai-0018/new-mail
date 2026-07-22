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

  describe('list drawer focus intent (drawer focus · )', () => {
    it('openListDrawer 三种 intent 都会 open + 记 intent', () => {
      const store = useUiStore()
      store.openListDrawer('keyboard')
      expect(store.listDrawerOpen).toBe(true)
      expect(store.listDrawerFocusIntent).toBe('keyboard')

      store.closeListDrawer()
      store.openListDrawer('action')
      expect(store.listDrawerFocusIntent).toBe('action')

      store.closeListDrawer()
      store.openListDrawer('hover')
      expect(store.listDrawerFocusIntent).toBe('hover')
    })

    it('closeListDrawer 清 intent 为 null', () => {
      const store = useUiStore()
      store.openListDrawer('keyboard')
      expect(store.listDrawerFocusIntent).toBe('keyboard')
      store.closeListDrawer()
      expect(store.listDrawerOpen).toBe(false)
      expect(store.listDrawerFocusIntent).toBeNull()
    })

    it('closeListDrawer({suppressRestore:true}) 设置 flag,openListDrawer 下次清 flag', () => {
      const store = useUiStore()
      store.openListDrawer('keyboard')
      // 模拟选邮件关抽屉
      store.closeListDrawer({ suppressRestore: true })
      expect(store.suppressNextDrawerRestore).toBe(true)

      // 下次 open 清 flag(避免污染下次非 suppress 关闭的 restore 判定)
      store.openListDrawer('hover')
      expect(store.suppressNextDrawerRestore).toBe(false)
    })

    it('closeListDrawer 默认(不带 suppressRestore)不改 flag', () => {
      const store = useUiStore()
      // 手动设 flag 为 true 模拟异常场景
      store.suppressNextDrawerRestore = true
      store.openListDrawer('keyboard')
      // open 清 flag(见上一测试)
      expect(store.suppressNextDrawerRestore).toBe(false)
      store.closeListDrawer() // 默认不带 suppressRestore
      expect(store.suppressNextDrawerRestore).toBe(false)
    })

    it('toggleListDrawer 兼容旧路径:未 open 时按 keyboard intent 打开', () => {
      const store = useUiStore()
      expect(store.listDrawerOpen).toBe(false)
      store.toggleListDrawer()
      expect(store.listDrawerOpen).toBe(true)
      expect(store.listDrawerFocusIntent).toBe('keyboard')
      store.toggleListDrawer()
      expect(store.listDrawerOpen).toBe(false)
      expect(store.listDrawerFocusIntent).toBeNull()
    })

    it('reset 清全部 drawer 相关状态', () => {
      const store = useUiStore()
      store.openListDrawer('action')
      store.suppressNextDrawerRestore = true
      store.reset()
      expect(store.listDrawerOpen).toBe(false)
      expect(store.listDrawerFocusIntent).toBeNull()
      expect(store.suppressNextDrawerRestore).toBe(false)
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
