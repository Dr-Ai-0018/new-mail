import { ref } from 'vue'
import * as usersApi from '@/api/users'
import type { UserSettings } from '@/api/users'
import { setLocale, SUPPORTED_LOCALES, type Locale } from '@/i18n'
import { useUiStore } from '@/stores/ui'

const settings = ref<UserSettings | null>(null)
const loading = ref(false)
const error = ref<string>('')
let loadPromise: Promise<UserSettings> | null = null

function applyLocaleFromSettings(s: UserSettings) {
  const lang = s.language
  if ((SUPPORTED_LOCALES as readonly string[]).includes(lang)) {
    setLocale(lang as Locale)
  }
}

function applyAppearanceFromSettings(s: UserSettings) {
  const ui = useUiStore()
  if (s.theme === 'light' || s.theme === 'dark') {
    ui.theme = s.theme
  }
  ui.navMode = s.navMode
}

async function ensureLoaded(): Promise<UserSettings | null> {
  if (settings.value) return settings.value
  if (loadPromise) return loadPromise.catch(() => null)
  loading.value = true
  error.value = ''
  loadPromise = usersApi.getSettings()
    .then((s) => {
      settings.value = s
      applyLocaleFromSettings(s)
      applyAppearanceFromSettings(s)
      return s
    })
    .catch((e: unknown) => {
      error.value = (e as { message?: string })?.message || 'Unable to load settings'
      throw e
    })
    .finally(() => {
      loading.value = false
      loadPromise = null
    })
  return loadPromise.catch(() => null)
}

async function save(patch: Partial<UserSettings>): Promise<UserSettings> {
  const updated = await usersApi.updateSettings(patch)
  settings.value = updated
  if (patch.language !== undefined) applyLocaleFromSettings(updated)
  if (patch.theme !== undefined || patch.navMode !== undefined) applyAppearanceFromSettings(updated)
  return updated
}

function reset() {
  settings.value = null
  loadPromise = null
  loading.value = false
  error.value = ''
}

export function useSettings() {
  return { settings, loading, error, ensureLoaded, save, reset }
}
