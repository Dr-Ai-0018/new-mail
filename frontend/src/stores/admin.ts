import { defineStore } from 'pinia'
import { ref } from 'vue'
import * as adminApi from '@/api/admin'
import type { ApiError } from '@/types'
import type {
  DashboardStats,
  AdminUser,
  AdminUserDetail,
  AdminUserListParams,
  AdminUserUpdate,
  SystemConfigResponse,
  SystemConfigUpdate,
  AuditLog,
  AuditLogListParams,
} from '@/api/admin'

function getErrorMessage(error: unknown, fallback: string): string {
  if (typeof error === 'object' && error !== null && 'message' in error) {
    const message = (error as ApiError).message
    if (typeof message === 'string' && message.trim()) {
      return message
    }
  }
  if (error instanceof Error && error.message.trim()) {
    return error.message
  }
  return fallback
}

export const useAdminStore = defineStore('admin', () => {
  // ── Dashboard ──
  const dashboard = ref<DashboardStats | null>(null)
  const loadingDashboard = ref(false)
  const dashboardError = ref('')

  async function fetchDashboard() {
    loadingDashboard.value = true
    dashboardError.value = ''
    try {
      dashboard.value = await adminApi.getDashboard()
    } catch (error) {
      dashboard.value = null
      dashboardError.value = getErrorMessage(error, 'Failed to load dashboard data.')
    } finally {
      loadingDashboard.value = false
    }
  }

  // ── Users ──
  const users = ref<AdminUser[]>([])
  const usersTotal = ref(0)
  const usersLoading = ref(false)
  const usersParams = ref<AdminUserListParams>({ limit: 20, offset: 0, sort_by: 'created_at', sort_order: 'desc' })
  const selectedUser = ref<AdminUserDetail | null>(null)
  const usersError = ref('')
  const userActionError = ref('')
  const selectedUserError = ref('')

  async function fetchUsers(params?: AdminUserListParams) {
    if (params) usersParams.value = { ...usersParams.value, ...params }
    usersLoading.value = true
    usersError.value = ''
    try {
      const data = await adminApi.getUsers(usersParams.value)
      users.value = data.users
      usersTotal.value = data.total
    } catch (error) {
      users.value = []
      usersTotal.value = 0
      usersError.value = getErrorMessage(error, 'Failed to load users.')
    } finally {
      usersLoading.value = false
    }
  }

  async function fetchUser(userId: number) {
    selectedUserError.value = ''
    try {
      selectedUser.value = await adminApi.getUser(userId)
    } catch (error) {
      selectedUser.value = null
      selectedUserError.value = getErrorMessage(error, 'Failed to load user details.')
    }
  }

  async function updateUser(userId: number, data: AdminUserUpdate) {
    userActionError.value = ''
    try {
      const updated = await adminApi.updateUser(userId, data)
      const idx = users.value.findIndex((u) => u.id === userId)
      if (idx >= 0) users.value[idx] = updated
      if (selectedUser.value?.id === userId) selectedUser.value = updated
      return updated
    } catch (error) {
      userActionError.value = getErrorMessage(error, 'Failed to update user.')
      throw error
    }
  }

  async function disableUser(userId: number) {
    userActionError.value = ''
    try {
      const updated = await adminApi.deleteUser(userId)
      const idx = users.value.findIndex((u) => u.id === userId)
      if (idx >= 0) users.value[idx] = updated
    } catch (error) {
      userActionError.value = getErrorMessage(error, 'Failed to disable user.')
      throw error
    }
  }

  async function resetPassword(userId: number) {
    userActionError.value = ''
    try {
      return await adminApi.resetUserPassword(userId)
    } catch (error) {
      userActionError.value = getErrorMessage(error, 'Failed to reset password.')
      throw error
    }
  }

  // ── Config ──
  const configData = ref<SystemConfigResponse | null>(null)
  const configLoading = ref(false)
  const configError = ref('')

  async function fetchConfig() {
    configLoading.value = true
    configError.value = ''
    try {
      configData.value = await adminApi.getConfig()
    } catch (error) {
      configData.value = null
      configError.value = getErrorMessage(error, 'Failed to load system configuration.')
    } finally {
      configLoading.value = false
    }
  }

  async function saveConfig(data: SystemConfigUpdate) {
    configError.value = ''
    try {
      configData.value = await adminApi.updateConfig(data)
      return configData.value
    } catch (error) {
      configError.value = getErrorMessage(error, 'Failed to save system configuration.')
      throw error
    }
  }

  // ── Developer approvals badge ──
  const devPendingCount = ref<number | null>(null)

  async function fetchDevPendingCount() {
    try {
      const data = await adminApi.listDevApplications('pending')
      devPendingCount.value = data.applications.length
    } catch {
      devPendingCount.value = null
    }
  }

  // ── Audit Logs ──
  const auditLogs = ref<AuditLog[]>([])
  const auditTotal = ref(0)
  const auditLoading = ref(false)
  const auditParams = ref<AuditLogListParams>({ limit: 50, offset: 0 })
  const auditError = ref('')

  async function fetchAuditLogs(params?: AuditLogListParams) {
    if (params) auditParams.value = { ...auditParams.value, ...params }
    auditLoading.value = true
    auditError.value = ''
    try {
      const data = await adminApi.getAuditLogs(auditParams.value)
      auditLogs.value = data.logs
      auditTotal.value = data.total
    } catch (error) {
      auditLogs.value = []
      auditTotal.value = 0
      auditError.value = getErrorMessage(error, 'Failed to load audit logs.')
    } finally {
      auditLoading.value = false
    }
  }

  return {
    dashboard,
    loadingDashboard,
    dashboardError,
    fetchDashboard,
    users,
    usersTotal,
    usersLoading,
    usersParams,
    selectedUser,
    usersError,
    userActionError,
    selectedUserError,
    fetchUsers,
    fetchUser,
    updateUser,
    disableUser,
    resetPassword,
    configData,
    configLoading,
    configError,
    fetchConfig,
    saveConfig,
    devPendingCount,
    fetchDevPendingCount,
    auditLogs,
    auditTotal,
    auditLoading,
    auditParams,
    auditError,
    fetchAuditLogs,
  }
})
