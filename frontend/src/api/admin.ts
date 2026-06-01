import { api } from './client'

// ── Dashboard ──

export interface DashboardStats {
  totalUsers: number
  activeUsers: number
  todayRegistered: number
  totalEmailsSent: number
  dbSizeMb?: number | null
}

export async function getDashboard(): Promise<DashboardStats> {
  return api.get('/admin/dashboard')
}

// ── Users ──

export interface AdminUser {
  id: number
  username: string
  email: string
  displayName: string
  isActive: boolean
  isAdmin: boolean
  createdAt: string
  updatedAt: string
}

export interface AdminUserDetail extends AdminUser {
  settings: Record<string, unknown>
  stalwartUsername: string
  tokenVersion: number
}

export interface AdminUserListResponse {
  users: AdminUser[]
  total: number
  limit: number
  offset: number
}

export interface AdminUserListParams {
  limit?: number
  offset?: number
  q?: string
  sort_by?: 'username' | 'email' | 'created_at' | 'display_name' | 'is_active' | 'is_admin'
  sort_order?: 'asc' | 'desc'
}

export async function getUsers(params: AdminUserListParams = {}): Promise<AdminUserListResponse> {
  const qs = new URLSearchParams()
  if (params.limit != null) qs.set('limit', String(params.limit))
  if (params.offset != null) qs.set('offset', String(params.offset))
  if (params.q) qs.set('q', params.q)
  if (params.sort_by) qs.set('sort_by', params.sort_by)
  if (params.sort_order) qs.set('sort_order', params.sort_order)
  const query = qs.toString()
  return api.get(`/admin/users${query ? '?' + query : ''}`)
}

export async function getUser(userId: number): Promise<AdminUserDetail> {
  const data = await api.get<{ user: AdminUserDetail }>(`/admin/users/${userId}`)
  return data.user
}

export interface AdminUserUpdate {
  displayName?: string
  isActive?: boolean
  isAdmin?: boolean
}

export async function updateUser(userId: number, data: AdminUserUpdate): Promise<AdminUserDetail> {
  const resp = await api.patch<{ user: AdminUserDetail }>(`/admin/users/${userId}`, data)
  return resp.user
}

export async function deleteUser(userId: number): Promise<AdminUserDetail> {
  const resp = await api.delete<{ user: AdminUserDetail }>(`/admin/users/${userId}`)
  return resp.user
}

export async function resetUserPassword(userId: number): Promise<{ status: string; temporaryPassword: string }> {
  return api.post(`/admin/users/${userId}/reset-password`)
}

// ── System Config ──

export interface SystemConfigEntry {
  key: string
  value: boolean | number
  updatedAt?: string | null
  updatedBy?: number | null
}

export interface SystemConfigResponse {
  config: Record<string, SystemConfigEntry>
}

export interface SystemConfigUpdate {
  registrationEnabled?: boolean
  defaultQuotaMb?: number
  rateLimitMultiplier?: number
}

export async function getConfig(): Promise<SystemConfigResponse> {
  return api.get('/admin/config')
}

export async function updateConfig(data: SystemConfigUpdate): Promise<SystemConfigResponse> {
  return api.patch('/admin/config', data)
}

// ── Audit Logs ──

export interface AuditLog {
  id: number
  userId: number | null
  action: string
  detail: Record<string, unknown>
  ip: string | null
  createdAt: string
}

export interface AuditLogListParams {
  limit?: number
  offset?: number
  action?: string
  userId?: number
  from?: string
  to?: string
}

export interface AuditLogListResponse {
  logs: AuditLog[]
  total: number
  limit: number
  offset: number
}

export async function getAuditLogs(params: AuditLogListParams = {}): Promise<AuditLogListResponse> {
  const qs = new URLSearchParams()
  if (params.limit != null) qs.set('limit', String(params.limit))
  if (params.offset != null) qs.set('offset', String(params.offset))
  if (params.action) qs.set('action', params.action)
  if (params.userId != null) qs.set('userId', String(params.userId))
  if (params.from) qs.set('from', params.from)
  if (params.to) qs.set('to', params.to)
  const query = qs.toString()
  return api.get(`/admin/audit-logs${query ? '?' + query : ''}`)
}
