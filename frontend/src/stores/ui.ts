import { defineStore } from 'pinia'
import { ref, watch } from 'vue'
import type { NavMode, ThemeMode, AttachmentUpload } from '@/types'

export interface ComposePrefill {
  to?: string
  /**
   * CC(CC-only):逗号分隔字符串,与 to 同风格;
   * 由 ComposeModal 的 parseRecipients 转 EmailRecipient[]。
   * BCC 暂不实现,需求明确扩展范围前不实现。
   */
  cc?: string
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
   * drawer focus hardening:**两个一次性 flag**,拆开消费,
   * 避免"选信后再直接点另一封邮件也被强制聚焦 subj"的焦点泄漏。
   *
   * - `suppressNextDrawerRestore`:useFocusTrap 卸载时消费,决定是否 restore caller。
   *   消费即清(消费者:useFocusTrap.options.onSuppressConsumed → consumeSuppressDrawerRestore())。
   * - `pendingDetailFocusHandoff`:EmailDetail 首次挂载 subj 时消费,决定是否接管焦点。
   *   消费即清(消费者:EmailDetail subjRef watch → consumeDrawerFocusHandoff())。
   *
   * 两个 flag 都由 `closeListDrawer({suppressRestore:true})` 同时设 true;
   * `openListDrawer` 与 `reset` 兜底清两个 flag,防御未消费的边界。
   */
  const suppressNextDrawerRestore = ref(false)
  const pendingDetailFocusHandoff = ref(false)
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
    // 每次 open 兜底清两个 handoff flag(消费即清,这里是防御性)。
    suppressNextDrawerRestore.value = false
    pendingDetailFocusHandoff.value = false
    listDrawerFocusIntent.value = intent
    listDrawerOpen.value = true
  }

  /**
   * drawer focus:关闭抽屉;suppressRestore=true 时 useFocusTrap 跳过 restore caller,
   * 焦点由 EmailDetail 接管到 .rd-subj。两个消费者独立 read+clear 各自 flag。
   *
   * 状态卫生:hover 抽屉不激活 trap → useFocusTrap 没有
   * entry → close 时 onSuppressConsumed 不会触发 → suppressNextDrawerRestore 会
   * 悬空为 true。故 hover intent 下**只**设 pendingDetailFocusHandoff,不设
   * suppressNextDrawerRestore,保持"两 flag 严格一次性消费"契约。
   */
  function closeListDrawer(options?: { suppressRestore?: boolean }) {
    if (options?.suppressRestore) {
      pendingDetailFocusHandoff.value = true
      if (listDrawerFocusIntent.value !== 'hover') {
        suppressNextDrawerRestore.value = true
      }
    }
    listDrawerOpen.value = false
    listDrawerFocusIntent.value = null
  }

  /**
   * useFocusTrap 消费:read 当前 suppress 值并 clear,返回被消费的值。
   * 每次 unmount 只会消费一次,即使后续没走 close 也不会污染下次 open。
   */
  function consumeSuppressDrawerRestore(): boolean {
    const v = suppressNextDrawerRestore.value
    suppressNextDrawerRestore.value = false
    return v
  }

  /**
   * EmailDetail 消费:read 当前 handoff 值并 clear,返回是否需要接管焦点。
   * 消费后立即 clear,避免"选信后再点另一封邮件也被强制聚焦 subj"的泄漏。
   */
  function consumeDrawerFocusHandoff(): boolean {
    const v = pendingDetailFocusHandoff.value
    pendingDetailFocusHandoff.value = false
    return v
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
    pendingDetailFocusHandoff.value = false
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
    pendingDetailFocusHandoff,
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
    consumeSuppressDrawerRestore,
    consumeDrawerFocusHandoff,
    reset,
  }
})
