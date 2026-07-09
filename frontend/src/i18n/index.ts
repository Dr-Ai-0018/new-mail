import { createI18n } from 'vue-i18n'
import enUS from './locales/en-US'
import zhCN from './locales/zh-CN'

export const SUPPORTED_LOCALES = ['en-US', 'zh-CN'] as const
export type Locale = (typeof SUPPORTED_LOCALES)[number]

export const FALLBACK_LOCALE: Locale = 'en-US'

function detectInitialLocale(): Locale {
  const stored = localStorage.getItem('kb-locale')
  if (stored && (SUPPORTED_LOCALES as readonly string[]).includes(stored)) {
    return stored as Locale
  }
  const nav = navigator.language
  if (nav.startsWith('zh')) return 'zh-CN'
  return 'en-US'
}

export const i18n = createI18n({
  legacy: false,
  locale: detectInitialLocale(),
  fallbackLocale: FALLBACK_LOCALE,
  messages: {
    'en-US': enUS,
    'zh-CN': zhCN,
  },
  missingWarn: false,
  fallbackWarn: false,
})

export function setLocale(locale: Locale) {
  i18n.global.locale.value = locale
  localStorage.setItem('kb-locale', locale)
  document.documentElement.lang = locale
}

setLocale(i18n.global.locale.value as Locale)
