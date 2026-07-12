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

  function toggleListDrawer() {
    listDrawerOpen.value = !listDrawerOpen.value
  }

  function reset() {
    composeOpen.value = false
    composePrefill.value = null
    commandPaletteOpen.value = false
    profileDropdownOpen.value = false
    shortcutsHelpOpen.value = false
    listDrawerOpen.value = false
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
    reset,
  }
})
