import { api } from './client'
import type { User } from '@/types'

export interface UserSettings {
  language: string
  timezone: string
  emailsPerPage: number
  textSignature: string
  htmlSignature: string
  signatureEnabled: boolean

  theme: 'light' | 'dark' | 'system'
  navMode: 'dock' | 'sidebar'
  density: 'compact' | 'comfortable'
  accentColor: string | null
  reduceMotion: boolean

  dateFormat: 'auto' | 'iso' | 'us' | 'eu'
  firstDayOfWeek: 0 | 1

  threadingEnabled: boolean
  markReadDelayMs: number
  sendDelaySeconds: number
  shortcutsEnabled: boolean

  signatureOnReply: boolean
  defaultComposeFormat: 'html' | 'plain'
  quoteStyle: 'prefix' | 'collapsed' | 'none'

  desktopNotifyEnabled: boolean
  notifySoundEnabled: boolean
  quietHoursStart: string | null
  quietHoursEnd: string | null

  remoteImages: 'always' | 'never' | 'prompt'
  sessionTimeoutMinutes: number
}

export async function getSettings(): Promise<UserSettings> {
  const data = await api.get<{ settings: UserSettings }>('/users/settings')
  return data.settings
}

export async function updateSettings(settings: Partial<UserSettings>): Promise<UserSettings> {
  const data = await api.patch<{ settings: UserSettings }>('/users/settings', settings)
  return data.settings
}

export async function resetSettings(): Promise<UserSettings> {
  const data = await api.post<{ settings: UserSettings }>('/users/settings/reset', {})
  return data.settings
}

export async function updateProfile(displayName: string): Promise<User> {
  const data = await api.patch<{ user: User }>('/users/profile', { displayName })
  return data.user
}

export async function changePassword(oldPassword: string, newPassword: string): Promise<void> {
  await api.post('/users/change-password', { oldPassword, newPassword })
}

export async function deleteAccount(password: string): Promise<void> {
  await api.request('/users/account', {
    method: 'DELETE',
    body: JSON.stringify({ password }),
  })
}
