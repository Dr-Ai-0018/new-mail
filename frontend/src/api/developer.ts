import { api } from '@/api/client'

// ── 开发者申请 ──

export type ApplicationStatus = 'pending' | 'approved' | 'rejected'

export interface DeveloperApplication {
  id: number
  userId: number
  reason: string
  requestedQuota: number
  status: ApplicationStatus
  reviewedBy: number | null
  reviewedAt: string | null
  reviewNote: string
  createdAt: string
}

export async function applyDeveloper(payload: {
  reason: string
  requestedQuota: number
}): Promise<DeveloperApplication> {
  const data = await api.post<{ application: DeveloperApplication }>('/users/developer/apply', payload)
  return data.application
}

export async function getMyApplication(): Promise<DeveloperApplication | null> {
  const data = await api.get<{ application: DeveloperApplication | null }>('/users/developer/application')
  return data.application
}

// ── API Token ──

export const DEV_SCOPES = [
  { key: 'mailboxes:read', desc: 'List managed mailboxes' },
  { key: 'mailboxes:write', desc: 'Create / delete managed mailboxes' },
  { key: 'messages:read', desc: 'Read and search messages' },
  { key: 'messages:send', desc: 'Send messages' },
  { key: 'messages:write', desc: 'Delete / flag / move messages' },
] as const

export interface ApiTokenInfo {
  id: number
  name: string
  prefix: string
  scopes: string[]
  lastUsedAt: string | null
  expiresAt: string | null
  revokedAt: string | null
  createdAt: string
}

export async function createToken(payload: {
  name: string
  scopes: string[]
  expiresInDays?: number | null
}): Promise<{ token: string; apiToken: ApiTokenInfo }> {
  return api.post('/dev/tokens', payload)
}

export async function listTokens(): Promise<ApiTokenInfo[]> {
  const data = await api.get<{ tokens: ApiTokenInfo[] }>('/dev/tokens')
  return data.tokens
}

export async function revokeToken(id: number): Promise<void> {
  await api.request(`/dev/tokens/${id}`, { method: 'DELETE' })
}

// ── 用量统计(S17.1 端点) ──

export interface DevDailyStat {
  date: string
  apiCalls: number
  errors: number
  sent: number
  errorRate: number
}

export interface DevStatsOverview {
  apiCalls: number
  errors: number
  sent: number
  errorRate: number
  daily: DevDailyStat[]
}

export async function getDevStats(): Promise<DevStatsOverview> {
  return api.get('/dev/stats/overview')
}

export interface DevApiLog {
  timestamp: string
  method: string
  path: string
  status: number
  latencyMs: number
  tokenPrefix: string
}

export async function getDevLogs(limit = 100): Promise<{ logs: DevApiLog[] }> {
  return api.get(`/dev/stats/logs?limit=${limit}`)
}

// ── 子邮箱(控制台会话端点,镜像 /api/dev/v1/mailboxes 契约) ──

export interface ManagedMailbox {
  id: number
  address: string
  localpart: string
  label: string
  status: 'active' | 'suspended'
  createdAt: string
}

export interface MailboxListResult {
  mailboxes: ManagedMailbox[]
  quotaUsed: number
  quotaLimit: number
}

export async function listDevMailboxes(): Promise<MailboxListResult> {
  return api.get('/dev/mailboxes')
}

export async function createDevMailbox(payload: {
  localpart: string
  label?: string
}): Promise<ManagedMailbox> {
  const data = await api.post<{ mailbox: ManagedMailbox }>('/dev/mailboxes', payload)
  return data.mailbox
}

export async function deleteDevMailbox(id: number): Promise<void> {
  await api.request(`/dev/mailboxes/${id}`, { method: 'DELETE' })
}
