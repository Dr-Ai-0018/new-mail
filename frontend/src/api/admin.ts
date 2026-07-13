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
  isDeveloper: boolean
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

// ── Developer applications (审批,S14 端点已上线) ──

export type DevApplicationStatus = 'pending' | 'approved' | 'rejected'

export interface DeveloperApplication {
  id: number
  userId: number
  reason: string
  requestedQuota: number
  status: DevApplicationStatus
  reviewedBy: number | null
  reviewedAt: string | null
  reviewNote: string
  createdAt: string
}

export interface DeveloperProfile {
  id: number
  userId: number
  status: 'active' | 'suspended'
  mailboxQuota: number
  approvedBy: number
  approvedAt: string
  note: string
}

export async function listDevApplications(
  status?: DevApplicationStatus,
): Promise<{ applications: DeveloperApplication[] }> {
  return api.get(`/admin/developer/applications${status ? '?status=' + status : ''}`)
}

export async function approveDevApplication(
  id: number,
  data: { quota: number; note?: string },
): Promise<{ application: DeveloperApplication; profile: DeveloperProfile }> {
  return api.post(`/admin/developer/applications/${id}/approve`, data)
}

export async function rejectDevApplication(
  id: number,
  data: { note: string },
): Promise<{ application: DeveloperApplication; profile: null }> {
  return api.post(`/admin/developer/applications/${id}/reject`, data)
}

// ── Developer management (治理,S17.1 契约 — 后端落地前调用会 404) ──

export interface AdminDeveloper {
  id: number
  userId: number
  username: string
  email: string
  status: 'active' | 'suspended'
  mailboxQuota: number
  quotaUsed: number
  tokenCount: number
  approvedAt: string
  note: string
}

export async function listDevelopers(): Promise<{ developers: AdminDeveloper[] }> {
  return api.get('/admin/developers')
}

export async function updateDeveloper(
  id: number,
  data: { mailboxQuota?: number; status?: 'active' | 'suspended' },
): Promise<{ developer: AdminDeveloper }> {
  return api.patch(`/admin/developers/${id}`, data)
}

export async function revokeDeveloperTokens(id: number): Promise<{ status: 'revoked'; count: number }> {
  return api.post(`/admin/developers/${id}/revoke-tokens`)
}

// ── Mailbox governance (邮箱治理,S17.1 契约 — 后端落地前调用会 404) ──

export interface AdminManagedMailbox {
  id: number
  address: string
  localpart: string
  label: string
  status: 'active' | 'suspended'
  ownerUserId: number
  ownerUsername: string
  createdAt: string
}

export async function listManagedMailboxes(
  params: { owner?: number; status?: string } = {},
): Promise<{ mailboxes: AdminManagedMailbox[]; total: number }> {
  const qs = new URLSearchParams()
  if (params.owner != null) qs.set('owner', String(params.owner))
  if (params.status) qs.set('status', params.status)
  const query = qs.toString()
  return api.get(`/admin/managed-mailboxes${query ? '?' + query : ''}`)
}

export async function updateManagedMailbox(
  id: number,
  data: { status: 'active' | 'suspended' },
): Promise<{ mailbox: AdminManagedMailbox }> {
  return api.patch(`/admin/managed-mailboxes/${id}`, data)
}

export async function deleteManagedMailbox(id: number): Promise<{ status: 'deleted' }> {
  return api.delete(`/admin/managed-mailboxes/${id}`)
}

// ── 统计与健康(S17.1) ──

export interface AdminStatsOverview {
  apiCalls: number
  errors: number
  sent: number
  errorRate: number
  daily: Array<{ date: string; apiCalls: number; errors: number; sent: number; errorRate: number }>
  totalDevelopers: number
  activeDevelopers: number
  managedMailboxes: number
}

export async function getAdminStats(): Promise<AdminStatsOverview> {
  return api.get('/admin/stats/overview')
}

export type HealthStatus = 'healthy' | 'down'

export interface AdminHealth {
  status: 'healthy' | 'degraded'
  services: Record<'database' | 'redis' | 'stalwart', { status: HealthStatus; detail: string | null }>
}

export async function getAdminHealth(): Promise<AdminHealth> {
  return api.get('/admin/health')
}
