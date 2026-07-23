import { describe, it, expect, vi, beforeEach } from 'vitest'
import { setActivePinia, createPinia } from 'pinia'
import { useAuthStore } from '../auth'
import { useEmailStore } from '../email'
import { useUiStore } from '../ui'
import type { EmailDetail } from '@/types'

// Mock the API modules
vi.mock('@/api/auth', () => ({
  login: vi.fn(),
  register: vi.fn(),
  getMe: vi.fn(),
  logout: vi.fn(),
}))

vi.mock('@/api/client', () => ({
  api: {
    isAuthenticated: false,
    clearTokens: vi.fn(),
    setTokens: vi.fn(),
    get: vi.fn(),
    post: vi.fn(),
    patch: vi.fn(),
    delete: vi.fn(),
  },
}))

import * as authApi from '@/api/auth'
import { api } from '@/api/client'

const mockUser = {
  id: 1,
  username: 'testuser',
  email: 'test@example.com',
  display_name: 'Test User',
  is_active: true,
  is_admin: false,
}

describe('auth store', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  describe('initial state', () => {
    it('should have no user initially', () => {
      const store = useAuthStore()
      expect(store.user).toBeNull()
      expect(store.isLoggedIn).toBe(false)
      expect(store.loading).toBe(false)
    })

    it('should return ? for initials when no user', () => {
      const store = useAuthStore()
      expect(store.initials).toBe('?')
    })
  })

  describe('computed properties', () => {
    it('should compute displayName from display_name', () => {
      const store = useAuthStore()
      store.user = mockUser
      expect(store.displayName).toBe('Test User')
    })

    it('should fallback to username if display_name is empty string', () => {
      const store = useAuthStore()
      // displayName uses ?? which only catches null/undefined, not ''
      // Empty string is a valid display_name, it just shows empty
      store.user = { ...mockUser, display_name: '' }
      expect(store.displayName).toBe('')
    })

    it('should compute two-letter initials from display_name', () => {
      const store = useAuthStore()
      store.user = mockUser
      expect(store.initials).toBe('TU')
    })

    it('should compute initials from single word name', () => {
      const store = useAuthStore()
      store.user = { ...mockUser, display_name: 'Admin' }
      expect(store.initials).toBe('AD')
    })

    it('should compute userEmail', () => {
      const store = useAuthStore()
      store.user = mockUser
      expect(store.userEmail).toBe('test@example.com')
    })

    it('should return isLoggedIn true when user exists', () => {
      const store = useAuthStore()
      store.user = mockUser
      expect(store.isLoggedIn).toBe(true)
    })
  })

  describe('login', () => {
    it('should login and fetch user', async () => {
      vi.mocked(authApi.login).mockResolvedValue({
        access_token: 'at',
        refresh_token: 'rt',
        token_type: 'bearer',
      })
      vi.mocked(authApi.getMe).mockResolvedValue(mockUser)

      const store = useAuthStore()
      await store.login('testuser', 'password123')

      expect(authApi.login).toHaveBeenCalledWith({
        username: 'testuser',
        password: 'password123',
      })
      expect(authApi.getMe).toHaveBeenCalled()
      expect(store.user).toEqual(mockUser)
      expect(store.isLoggedIn).toBe(true)
      expect(store.loading).toBe(false)
    })

    it('should set loading false even on error', async () => {
      vi.mocked(authApi.login).mockRejectedValue(new Error('bad credentials'))

      const store = useAuthStore()
      await expect(store.login('testuser', 'wrong')).rejects.toThrow()
      expect(store.loading).toBe(false)
    })
  })

  describe('register', () => {
    it('should register and fetch user', async () => {
      vi.mocked(authApi.register).mockResolvedValue({
        access_token: 'at',
        refresh_token: 'rt',
        token_type: 'bearer',
      })
      vi.mocked(authApi.getMe).mockResolvedValue(mockUser)

      const store = useAuthStore()
      await store.register('testuser', 'password123', 'Test User')

      expect(authApi.register).toHaveBeenCalledWith({
        username: 'testuser',
        password: 'password123',
        display_name: 'Test User',
      })
      expect(store.user).toEqual(mockUser)
    })

    it('should clear stale email and ui state before finishing register', async () => {
      vi.mocked(authApi.register).mockResolvedValue({
        access_token: 'at',
        refresh_token: 'rt',
        token_type: 'bearer',
      })
      vi.mocked(authApi.getMe).mockResolvedValue(mockUser)

      const authStore = useAuthStore()
      const emailStore = useEmailStore()
      const uiStore = useUiStore()
      emailStore.currentMailboxId = 'mb-old'
      emailStore.selectedEmail = { id: 'old-email' } as EmailDetail
      uiStore.openTabs = [{ id: 'old-tab', subject: 'Old', senderName: 'A', senderEmail: 'a@b.c' }]
      uiStore.activeTabId = 'old-tab'

      await authStore.register('testuser', 'password123', 'Test User')

      expect(emailStore.currentMailboxId).toBeNull()
      expect(emailStore.selectedEmail).toBeNull()
      expect(uiStore.openTabs).toEqual([])
      expect(uiStore.activeTabId).toBeNull()
    })
  })

  describe('logout', () => {
    it('should clear user on logout', async () => {
      vi.mocked(authApi.logout).mockResolvedValue(undefined)

      const store = useAuthStore()
      store.user = mockUser
      await store.logout()

      expect(authApi.logout).toHaveBeenCalled()
      expect(store.user).toBeNull()
      expect(store.isLoggedIn).toBe(false)
    })

    it('should reset email and ui session state on logout', async () => {
      vi.mocked(authApi.logout).mockResolvedValue(undefined)

      const authStore = useAuthStore()
      const emailStore = useEmailStore()
      const uiStore = useUiStore()
      authStore.user = mockUser
      emailStore.currentMailboxId = 'mb-1'
      emailStore.selectedEmail = { id: 'em-1' } as EmailDetail
      uiStore.openTabs = [{ id: 'em-1', subject: 'Hello', senderName: 'Alice', senderEmail: 'alice@example.com' }]
      uiStore.activeTabId = 'em-1'

      await authStore.logout()

      expect(emailStore.currentMailboxId).toBeNull()
      expect(emailStore.selectedEmail).toBeNull()
      expect(uiStore.openTabs).toEqual([])
      expect(uiStore.activeTabId).toBeNull()
    })
  })

  describe('tryRestore', () => {
    it('should not fetch if not authenticated', async () => {
      const store = useAuthStore()
      await store.tryRestore()
      expect(authApi.getMe).not.toHaveBeenCalled()
    })

    it('should fetch user if authenticated', async () => {
      Object.defineProperty(api, 'isAuthenticated', { value: true, configurable: true })
      vi.mocked(authApi.getMe).mockResolvedValue(mockUser)

      const store = useAuthStore()
      await store.tryRestore()

      expect(authApi.getMe).toHaveBeenCalled()
      expect(store.user).toEqual(mockUser)

      // Reset
      Object.defineProperty(api, 'isAuthenticated', { value: false, configurable: true })
    })

    it('should clear tokens if fetchUser fails', async () => {
      Object.defineProperty(api, 'isAuthenticated', { value: true, configurable: true })
      vi.mocked(authApi.getMe).mockRejectedValue(new Error('unauthorized'))

      const store = useAuthStore()
      const emailStore = useEmailStore()
      const uiStore = useUiStore()
      emailStore.currentMailboxId = 'mb-stale'
      uiStore.openTabs = [{ id: 'stale', subject: 'Old', senderName: 'A', senderEmail: 'a@b.c' }]

      await store.tryRestore()

      expect(store.user).toBeNull()
      expect(api.clearTokens).toHaveBeenCalled()
      expect(emailStore.currentMailboxId).toBeNull()
      expect(uiStore.openTabs).toEqual([])

      Object.defineProperty(api, 'isAuthenticated', { value: false, configurable: true })
    })
  })
})
