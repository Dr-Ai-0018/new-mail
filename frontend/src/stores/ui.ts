import { defineStore } from 'pinia'
import { ref, watch } from 'vue'
import type { NavMode, ThemeMode } from '@/types'

export const useUiStore = defineStore('ui', () => {
  const navMode = ref<NavMode>(
    (localStorage.getItem('kb-nav-mode') as NavMode) || 'dock',
  )
  const theme = ref<ThemeMode>(
    (localStorage.getItem('kb-theme') as ThemeMode) || 'light',
  )
  const composeOpen = ref(false)
  const commandPaletteOpen = ref(false)
  const profileDropdownOpen = ref(false)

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
    composeOpen.value = !composeOpen.value
  }

  function toggleCommandPalette() {
    commandPaletteOpen.value = !commandPaletteOpen.value
  }

  function toggleProfileDropdown() {
    profileDropdownOpen.value = !profileDropdownOpen.value
  }

  function closeAllOverlays() {
    composeOpen.value = false
    commandPaletteOpen.value = false
    profileDropdownOpen.value = false
  }

  watch(theme, (val) => {
    localStorage.setItem('kb-theme', val)
    applyTheme()
  })

  watch(navMode, (val) => {
    localStorage.setItem('kb-nav-mode', val)
    applyNavMode()
  })

  // Apply on init
  applyTheme()
  applyNavMode()

  return {
    navMode,
    theme,
    composeOpen,
    commandPaletteOpen,
    profileDropdownOpen,
    toggleTheme,
    toggleNavMode,
    toggleCompose,
    toggleCommandPalette,
    toggleProfileDropdown,
    closeAllOverlays,
  }
})
