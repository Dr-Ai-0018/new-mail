import { useSettings } from '@/composables/useSettings'
import { useUiStore } from '@/stores/ui'

export function useAppearancePrefs() {
  const ui = useUiStore()
  const { save } = useSettings()

  async function toggleTheme() {
    const previousTheme = ui.theme
    const nextTheme = previousTheme === 'light' ? 'dark' : 'light'
    ui.theme = nextTheme
    try {
      await save({ theme: nextTheme })
    } catch (error) {
      ui.theme = previousTheme
      console.error('[appearance] failed to persist theme', error)
    }
  }

  async function toggleNavMode() {
    const previousNavMode = ui.navMode
    const nextNavMode = previousNavMode === 'dock' ? 'sidebar' : 'dock'
    ui.navMode = nextNavMode
    try {
      await save({ navMode: nextNavMode })
    } catch (error) {
      ui.navMode = previousNavMode
      console.error('[appearance] failed to persist nav mode', error)
    }
  }

  return {
    toggleTheme,
    toggleNavMode,
  }
}
