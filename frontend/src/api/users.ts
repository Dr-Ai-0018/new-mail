import { api } from './client'
import type { User } from '@/types'

export interface UserSettings {
  language: string
  timezone: string
  emailsPerPage: number
  textSignature: string
  htmlSignature: string
  signatureEnabled?: boolean
}

export async function getSettings(): Promise<UserSettings> {
  const data = await api.get<{ settings: UserSettings }>('/users/settings')
  return data.settings
}

export async function updateSettings(settings: Partial<UserSettings>): Promise<UserSettings> {
  const data = await api.patch<{ settings: UserSettings }>('/users/settings', settings)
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
