import { defineStore } from 'pinia'
import { ref, watch } from 'vue'
import type { NavMode, ThemeMode, AttachmentUpload } from '@/types'

export interface ComposePrefill {
  to?: string
  subject?: string
  body?: string
  inReplyToId?: string
  attachments?: AttachmentUpload[]
}

export interface EmailTab {
  id: string
  subject: string
  senderName: string
  senderEmail: string
}

/**
 * ListDrawer 打开来源(drawer focus):
 * - keyboard:`l` 快捷键触发,抢焦点到 .ld-close
 * - hover:.list-trigger hover 打开,**不抢焦点**(useFocusTrap 通过 disabled option 停用)
 * - action:sidebar/dock/其他业务动作触发,抢焦点
 * - null:已关闭
 */
export type ListDrawerFocusIntent = 'keyboard' | 'hover' | 'action' | null

export const useUiStore = defineStore('ui', () => {
  const navMode = ref<NavMode>(
    (localStorage.getItem('kb-nav-mode') as NavMode) || 'dock',
  )
  const theme = ref<ThemeMode>(
    (localStorage.getItem('kb-theme') as ThemeMode) || 'light',
  )
  const composeOpen = ref(false)
  const composePrefill = ref<ComposePrefill | null>(null)
  const commandPaletteOpen = ref(false)
  const profileDropdownOpen = ref(false)
  const shortcutsHelpOpen = ref(false)

  // ── Stage UI state ──
  const listDrawerOpen = ref(false)
  /** drawer focus:当前抽屉的打开来源,useFocusTrap 据此决定是否抢焦点。 */
  const listDrawerFocusIntent = ref<ListDrawerFocusIntent>(null)
  /**
   * drawer focus:选邮件关抽屉时置 true,useFocusTrap 会跳过 restore,
   * 交由 EmailDetail onMounted focus 到 `.rd-subj`。
   * closeListDrawer 消费一次后自动复位。
   */
  const suppressNextDrawerRestore = ref(false)
  const openTabs = ref<EmailTab[]>([])
  const activeTabId = ref<string | null>(null)
  const cardViewOpen = ref(false)
  const zenMode = ref(false)

  function applyTheme() {
    document.documentElement.dataset['theme'] = theme.value
  }

  function applyNavMode() {
    document.documentElement.dataset['nav'] = navMode.value
  }

  function toggleTheme() {
    theme.value = theme.value === 'light' ? 'dark' : 'light'
  }

  function toggleNavMode() {
    navMode.value = navMode.value === 'dock' ? 'sidebar' : 'dock'
  }

  function toggleCompose() {
    if (composeOpen.value) {
      composeOpen.value = false
      composePrefill.value = null
    } else {
      composePrefill.value = null
      composeOpen.value = true
    }
  }

  function openComposeWith(prefill: ComposePrefill) {
    composePrefill.value = prefill
    composeOpen.value = true
  }

  function toggleCommandPalette() {
    commandPaletteOpen.value = !commandPaletteOpen.value
  }

  function toggleProfileDropdown() {
    profileDropdownOpen.value = !profileDropdownOpen.value
  }

  function toggleShortcutsHelp() {
    shortcutsHelpOpen.value = !shortcutsHelpOpen.value
  }

  function closeAllOverlays() {
    composeOpen.value = false
    composePrefill.value = null
    commandPaletteOpen.value = false
    profileDropdownOpen.value = false
    shortcutsHelpOpen.value = false
    cardViewOpen.value = false
  }

  // ── Tab management ──

  function openTab(tab: EmailTab) {
    if (!openTabs.value.find((t) => t.id === tab.id)) {
      openTabs.value.push(tab)
    }
    activeTabId.value = tab.id
  }

  function closeTab(tabId: string) {
    const idx = openTabs.value.findIndex((t) => t.id === tabId)
    if (idx < 0) return
    openTabs.value.splice(idx, 1)
    if (activeTabId.value === tabId) {
      const next = openTabs.value[Math.min(idx, openTabs.value.length - 1)]
      activeTabId.value = next?.id ?? null
    }
  }

  function switchTab(tabId: string) {
    activeTabId.value = tabId
  }

  function toggleZenMode() {
    zenMode.value = !zenMode.value
  }

  function toggleCardView() {
    cardViewOpen.value = !cardViewOpen.value
  }

  /**
   * drawer focus:明确 intent 打开抽屉。
   * hover → 不抢焦点;keyboard/action → useFocusTrap 抢焦点到 .ld-close。
   */
  function openListDrawer(intent: Exclude<ListDrawerFocusIntent, null>) {
    // 每次 open 清 suppress flag,避免上次遗留污染下次 close 的 restore 判定。
    suppressNextDrawerRestore.value = false
    listDrawerFocusIntent.value = intent
    listDrawerOpen.value = true
  }

  /**
   * drawer focus:关闭抽屉;suppressRestore=true 时 useFocusTrap 不 restore 到 caller,
   * 交给下游(EmailDetail onMounted)处理焦点(选邮件路径)。
   */
  function closeListDrawer(options?: { suppressRestore?: boolean }) {
    if (options?.suppressRestore) {
      suppressNextDrawerRestore.value = true
    }
    listDrawerOpen.value = false
    listDrawerFocusIntent.value = null
  }

  /** 兼容旧调用点:按 keyboard intent 切换。 */
  function toggleListDrawer() {
    if (listDrawerOpen.value) {
      closeListDrawer()
    } else {
      openListDrawer('keyboard')
    }
  }

  function reset() {
    composeOpen.value = false
    composePrefill.value = null
    commandPaletteOpen.value = false
    profileDropdownOpen.value = false
    shortcutsHelpOpen.value = false
    listDrawerOpen.value = false
    listDrawerFocusIntent.value = null
    suppressNextDrawerRestore.value = false
    openTabs.value = []
    activeTabId.value = null
    cardViewOpen.value = false
    zenMode.value = false
  }

  watch(theme, (val) => {
    localStorage.setItem('kb-theme', val)
    applyTheme()
  })

  watch(navMode, (val) => {
    localStorage.setItem('kb-nav-mode', val)
    applyNavMode()
  })

  applyTheme()
  applyNavMode()

  return {
    navMode,
    theme,
    composeOpen,
    composePrefill,
    commandPaletteOpen,
    profileDropdownOpen,
    shortcutsHelpOpen,
    listDrawerOpen,
    listDrawerFocusIntent,
    suppressNextDrawerRestore,
    openTabs,
    activeTabId,
    cardViewOpen,
    zenMode,
    toggleTheme,
    toggleNavMode,
    toggleCompose,
    openComposeWith,
    toggleCommandPalette,
    toggleProfileDropdown,
    toggleShortcutsHelp,
    closeAllOverlays,
    openTab,
    closeTab,
    switchTab,
    toggleZenMode,
    toggleCardView,
    toggleListDrawer,
    openListDrawer,
    closeListDrawer,
    reset,
  }
})
