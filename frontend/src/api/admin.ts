import { api } from './client'

// ── Dashboard ──

export interface DashboardStats {
  total_users: number
  active_users: number
  today_registered: number
  total_emails_sent?: number
  db_size_mb?: number
}

export async function getDashboard(): Promise<DashboardStats> {
  return api.get('/admin/dashboard')
}

// ── Users ──

export interface AdminUser {
  id: number
  username: string
  email: string
  display_name: string
  is_active: boolean
  is_admin: boolean
  created_at: string
  last_login_at?: string | null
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
  sort_by?: 'username' | 'email' | 'created_at'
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

export async function getUser(userId: number): Promise<AdminUser> {
  return api.get(`/admin/users/${userId}`)
}

export interface AdminUserUpdate {
  display_name?: string
  is_active?: boolean
  is_admin?: boolean
}

export async function updateUser(userId: number, data: AdminUserUpdate): Promise<AdminUser> {
  return api.patch(`/admin/users/${userId}`, data)
}

export async function deleteUser(userId: number): Promise<void> {
  return api.delete(`/admin/users/${userId}`)
}

export async function resetUserPassword(userId: number): Promise<{ password: string }> {
  return api.post(`/admin/users/${userId}/reset-password`)
}

// ── System Config ──

export interface SystemConfig {
  registration_enabled: boolean
  default_quota_mb: number
  rate_limit_multiplier: number
  [key: string]: unknown
}

export async function getConfig(): Promise<SystemConfig> {
  return api.get('/admin/config')
}

export async function updateConfig(data: Partial<SystemConfig>): Promise<SystemConfig> {
  return api.patch('/admin/config', data)
}

// ── Audit Logs ──

export interface AuditLog {
  id: number
  user_id: number | null
  action: string
  detail: Record<string, unknown> | null
  ip: string | null
  created_at: string
  username?: string
}

export interface AuditLogListParams {
  limit?: number
  offset?: number
  action?: string
  user_id?: number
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
  if (params.user_id != null) qs.set('user_id', String(params.user_id))
  if (params.from) qs.set('from', params.from)
  if (params.to) qs.set('to', params.to)
  const query = qs.toString()
  return api.get(`/admin/audit-logs${query ? '?' + query : ''}`)
}
