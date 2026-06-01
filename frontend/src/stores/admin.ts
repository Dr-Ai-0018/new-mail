import { defineStore } from 'pinia'
import { ref } from 'vue'
import * as adminApi from '@/api/admin'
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

export const useAdminStore = defineStore('admin', () => {
  // ── Dashboard ──
  const dashboard = ref<DashboardStats | null>(null)
  const loadingDashboard = ref(false)

  async function fetchDashboard() {
    loadingDashboard.value = true
    try {
      dashboard.value = await adminApi.getDashboard()
    } catch {
      dashboard.value = null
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

  async function fetchUsers(params?: AdminUserListParams) {
    if (params) usersParams.value = { ...usersParams.value, ...params }
    usersLoading.value = true
    try {
      const data = await adminApi.getUsers(usersParams.value)
      users.value = data.users
      usersTotal.value = data.total
    } catch {
      users.value = []
      usersTotal.value = 0
    } finally {
      usersLoading.value = false
    }
  }

  async function fetchUser(userId: number) {
    try {
      selectedUser.value = await adminApi.getUser(userId)
    } catch {
      selectedUser.value = null
    }
  }

  async function updateUser(userId: number, data: AdminUserUpdate) {
    const updated = await adminApi.updateUser(userId, data)
    // 更新列表中的用户
    const idx = users.value.findIndex((u) => u.id === userId)
    if (idx >= 0) users.value[idx] = updated
    if (selectedUser.value?.id === userId) selectedUser.value = updated
    return updated
  }

  async function disableUser(userId: number) {
    const updated = await adminApi.deleteUser(userId)
    const idx = users.value.findIndex((u) => u.id === userId)
    if (idx >= 0) users.value[idx] = updated
  }

  async function resetPassword(userId: number) {
    return adminApi.resetUserPassword(userId)
  }

  // ── Config ──
  const configData = ref<SystemConfigResponse | null>(null)
  const configLoading = ref(false)

  async function fetchConfig() {
    configLoading.value = true
    try {
      configData.value = await adminApi.getConfig()
    } catch {
      configData.value = null
    } finally {
      configLoading.value = false
    }
  }

  async function saveConfig(data: SystemConfigUpdate) {
    configData.value = await adminApi.updateConfig(data)
    return configData.value
  }

  // ── Audit Logs ──
  const auditLogs = ref<AuditLog[]>([])
  const auditTotal = ref(0)
  const auditLoading = ref(false)
  const auditParams = ref<AuditLogListParams>({ limit: 50, offset: 0 })

  async function fetchAuditLogs(params?: AuditLogListParams) {
    if (params) auditParams.value = { ...auditParams.value, ...params }
    auditLoading.value = true
    try {
      const data = await adminApi.getAuditLogs(auditParams.value)
      auditLogs.value = data.logs
      auditTotal.value = data.total
    } catch {
      auditLogs.value = []
      auditTotal.value = 0
    } finally {
      auditLoading.value = false
    }
  }

  return {
    dashboard,
    loadingDashboard,
    fetchDashboard,
    users,
    usersTotal,
    usersLoading,
    usersParams,
    selectedUser,
    fetchUsers,
    fetchUser,
    updateUser,
    disableUser,
    resetPassword,
    configData,
    configLoading,
    fetchConfig,
    saveConfig,
    auditLogs,
    auditTotal,
    auditLoading,
    auditParams,
    fetchAuditLogs,
  }
})
