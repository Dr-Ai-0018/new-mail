import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import { createAppRouter } from '../index'

const { mockApi, mockAuthStore } = vi.hoisted(() => ({
  mockApi: { isAuthenticated: false },
  mockAuthStore: {
    user: null as null | { is_admin: boolean },
    fetchUser: vi.fn(),
    tryRestore: undefined as undefined | (() => Promise<void>),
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
    mockAuthStore.tryRestore = undefined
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


describe('session restore', () => {
  beforeEach(() => {
    vi.resetModules()
    mockApi.isAuthenticated = true
    mockAuthStore.user = { is_admin: false }
    window.history.replaceState({}, '', '/')
  })

  it('restores the session once, not on every navigation', async () => {
    // Every settings tab is its own route, so a guard that restores per
    // navigation turns a few clicks into a run of GET /auth/me.
    const tryRestore = vi.fn(async () => {})
    mockAuthStore.tryRestore = tryRestore
    const { createAppRouter: create } = await import('../index')
    const router = create(createMemoryHistory())

    await router.push('/mail/inbox')
    await router.push('/settings/account')
    await router.push('/settings/appearance')
    await router.push('/settings/filters')

    expect(tryRestore).toHaveBeenCalledTimes(1)
  })

  it('restores again after the tokens go away and come back', async () => {
    const tryRestore = vi.fn(async () => {})
    mockAuthStore.tryRestore = tryRestore
    const { createAppRouter: create } = await import('../index')
    const router = create(createMemoryHistory())

    await router.push('/mail/inbox')
    expect(tryRestore).toHaveBeenCalledTimes(1)

    mockApi.isAuthenticated = false
    await router.push('/login')
    mockApi.isAuthenticated = true
    await router.push('/mail/inbox')

    expect(tryRestore).toHaveBeenCalledTimes(2)
  })
})
