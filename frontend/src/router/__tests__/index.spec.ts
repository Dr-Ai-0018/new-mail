import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import { createAppRouter } from '../index'

const { mockApi, mockAuthStore } = vi.hoisted(() => ({
  mockApi: { isAuthenticated: false },
  mockAuthStore: {
    user: null as null | { is_admin: boolean },
    fetchUser: vi.fn(),
  },
}))

vi.mock('@/api/client', () => ({
  api: mockApi,
}))

vi.mock('@/stores/auth', () => ({
  useAuthStore: () => mockAuthStore,
}))

describe('admin router guard', () => {
  beforeEach(() => {
    mockApi.isAuthenticated = false
    mockAuthStore.user = null
    mockAuthStore.fetchUser = vi.fn()
    window.history.replaceState({}, '', '/')
  })

  it('redirects logged-in non-admin users away from admin routes', async () => {
    mockApi.isAuthenticated = true
    mockAuthStore.user = { is_admin: false }
    const router = createAppRouter(createMemoryHistory())

    await router.push('/admin/users')

    expect(router.currentRoute.value.name).toBe('mail')
    expect(router.currentRoute.value.fullPath).toBe('/mail/inbox')
  })

  it('waits for fetchUser on hard refresh before allowing admins in', async () => {
    mockApi.isAuthenticated = true
    mockAuthStore.user = null
    mockAuthStore.fetchUser = vi.fn(async () => {
      mockAuthStore.user = { is_admin: true }
    })
    const router = createAppRouter(createMemoryHistory())

    await router.push('/admin/users')

    expect(mockAuthStore.fetchUser).toHaveBeenCalledTimes(1)
    expect(router.currentRoute.value.name).toBe('admin-users')
    expect(router.currentRoute.value.fullPath).toBe('/admin/users')
  })
})
