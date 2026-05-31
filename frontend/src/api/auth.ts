import { api } from './client'
import type { User, TokenResponse } from '@/types'

export interface LoginPayload {
  username: string
  password: string
}

export interface RegisterPayload {
  username: string
  password: string
  display_name: string
}

export async function login(payload: LoginPayload): Promise<TokenResponse> {
  const data = await api.post<TokenResponse>('/auth/login', payload)
  api.setTokens(data.access_token, data.refresh_token)
  return data
}

export async function register(payload: RegisterPayload): Promise<TokenResponse> {
  const data = await api.post<TokenResponse>('/auth/register', payload)
  api.setTokens(data.access_token, data.refresh_token)
  return data
}

export async function getMe(): Promise<User> {
  return api.get<User>('/auth/me')
}

export function logout() {
  api.clearTokens()
}
