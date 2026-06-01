import { defineStore } from 'pinia'
import { ref, watch } from 'vue'
import type { NavMode, ThemeMode } from '@/types'

export interface ComposePrefill {
  to?: string
  subject?: string
  body?: string
  inReplyToId?: string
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
    toggleTheme,
    toggleNavMode,
    toggleCompose,
    openComposeWith,
    toggleCommandPalette,
    toggleProfileDropdown,
    toggleShortcutsHelp,
    closeAllOverlays,
  }
})
