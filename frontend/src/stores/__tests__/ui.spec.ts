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

    it('closeListDrawer({suppressRestore:true}) 从 keyboard/action intent → 同时设两个 flag', () => {
      const store = useUiStore()
      store.openListDrawer('keyboard')
      store.closeListDrawer({ suppressRestore: true })
      expect(store.suppressNextDrawerRestore).toBe(true)
      expect(store.pendingDetailFocusHandoff).toBe(true)

      store.openListDrawer('action')
      store.closeListDrawer({ suppressRestore: true })
      expect(store.suppressNextDrawerRestore).toBe(true)
      expect(store.pendingDetailFocusHandoff).toBe(true)
    })

    it('closeListDrawer({suppressRestore:true}) 从 hover intent → 只设 pendingDetailFocusHandoff(状态卫生)', () => {
      const store = useUiStore()
      store.openListDrawer('hover')
      // hover 不激活 trap,useFocusTrap 无 entry → onSuppressConsumed 不会触发 →
      // suppressNextDrawerRestore 若设 true 会悬空。故只设 pendingDetailFocusHandoff。
      store.closeListDrawer({ suppressRestore: true })
      expect(store.suppressNextDrawerRestore).toBe(false)
      expect(store.pendingDetailFocusHandoff).toBe(true)
    })

    it('openListDrawer 兜底清两个 handoff flag', () => {
      const store = useUiStore()
      store.suppressNextDrawerRestore = true
      store.pendingDetailFocusHandoff = true
      store.openListDrawer('keyboard')
      expect(store.suppressNextDrawerRestore).toBe(false)
      expect(store.pendingDetailFocusHandoff).toBe(false)
    })

    it('consumeSuppressDrawerRestore:read + clear,一次性消费', () => {
      const store = useUiStore()
      store.suppressNextDrawerRestore = true
      expect(store.consumeSuppressDrawerRestore()).toBe(true)
      expect(store.suppressNextDrawerRestore).toBe(false)
      // 二次消费返回 false,不再触发
      expect(store.consumeSuppressDrawerRestore()).toBe(false)
    })

    it('consumeDrawerFocusHandoff:read + clear,一次性消费', () => {
      const store = useUiStore()
      store.pendingDetailFocusHandoff = true
      expect(store.consumeDrawerFocusHandoff()).toBe(true)
      expect(store.pendingDetailFocusHandoff).toBe(false)
      // 二次消费返回 false —— 这是 drawer focus hardening 修的关键泄漏点:
      // 选信后再点另一封邮件也 focus subj 的 bug 就是这里没清 flag。
      expect(store.consumeDrawerFocusHandoff()).toBe(false)
    })

    it('closeListDrawer 默认(不带 suppressRestore)不改任何 flag', () => {
      const store = useUiStore()
      store.openListDrawer('keyboard')
      // open 已清 flag(见上一测试)
      expect(store.suppressNextDrawerRestore).toBe(false)
      expect(store.pendingDetailFocusHandoff).toBe(false)
      store.closeListDrawer() // 默认不带 suppressRestore
      expect(store.suppressNextDrawerRestore).toBe(false)
      expect(store.pendingDetailFocusHandoff).toBe(false)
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

    it('reset 清全部 drawer 相关状态(含两个 handoff flag)', () => {
      const store = useUiStore()
      store.openListDrawer('action')
      store.suppressNextDrawerRestore = true
      store.pendingDetailFocusHandoff = true
      store.reset()
      expect(store.listDrawerOpen).toBe(false)
      expect(store.listDrawerFocusIntent).toBeNull()
      expect(store.suppressNextDrawerRestore).toBe(false)
      expect(store.pendingDetailFocusHandoff).toBe(false)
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
