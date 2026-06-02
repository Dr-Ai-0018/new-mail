import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { useAdminStore } from '../admin'

vi.mock('@/api/admin', () => ({
  getDashboard: vi.fn(),
  getUsers: vi.fn(),
  getUser: vi.fn(),
  updateUser: vi.fn(),
  deleteUser: vi.fn(),
  resetUserPassword: vi.fn(),
  getConfig: vi.fn(),
  updateConfig: vi.fn(),
  getAuditLogs: vi.fn(),
}))

import * as adminApi from '@/api/admin'

describe('admin store', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('records dashboard fetch errors instead of silently blanking', async () => {
    vi.mocked(adminApi.getDashboard).mockRejectedValue({ message: 'Dashboard exploded' })

    const store = useAdminStore()
    await store.fetchDashboard()

    expect(store.dashboard).toBeNull()
    expect(store.dashboardError).toBe('Dashboard exploded')
  })

  it('records config save errors for the view to display', async () => {
    vi.mocked(adminApi.updateConfig).mockRejectedValue({ message: 'Config save failed' })

    const store = useAdminStore()
    await expect(store.saveConfig({ rateLimitMultiplier: 2 })).rejects.toEqual({ message: 'Config save failed' })
    expect(store.configError).toBe('Config save failed')
  })

  it('clears prior errors after a successful fetch', async () => {
    vi.mocked(adminApi.getUsers)
      .mockRejectedValueOnce({ message: 'Load failed' })
      .mockResolvedValueOnce({ users: [], total: 0, limit: 20, offset: 0 })

    const store = useAdminStore()
    await store.fetchUsers()
    expect(store.usersError).toBe('Load failed')

    await store.fetchUsers()
    expect(store.usersError).toBe('')
  })
})
