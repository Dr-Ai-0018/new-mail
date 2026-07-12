import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'

// We need to test the ApiClient class directly
// Reset module between tests to get fresh instances
let ApiClientModule: typeof import('../client')

describe('ApiClient', () => {
  const originalFetch = globalThis.fetch

  beforeEach(async () => {
    localStorage.clear()
    // Reset the module to get a fresh ApiClient instance
    vi.resetModules()
    ApiClientModule = await import('../client')
  })

  afterEach(() => {
    globalThis.fetch = originalFetch
  })

  describe('token management', () => {
    it('should start unauthenticated', () => {
      expect(ApiClientModule.api.isAuthenticated).toBe(false)
    })

    it('should become authenticated after setTokens', () => {
      ApiClientModule.api.setTokens('access123', 'refresh456')
      expect(ApiClientModule.api.isAuthenticated).toBe(true)
      expect(localStorage.getItem('access_token')).toBe('access123')
      expect(localStorage.getItem('refresh_token')).toBe('refresh456')
    })

    it('should clear tokens', () => {
      ApiClientModule.api.setTokens('a', 'r')
      ApiClientModule.api.clearTokens()
      expect(ApiClientModule.api.isAuthenticated).toBe(false)
      expect(localStorage.getItem('access_token')).toBeNull()
      expect(localStorage.getItem('refresh_token')).toBeNull()
    })

    it('should restore tokens from localStorage', async () => {
      localStorage.setItem('access_token', 'stored-at')
      localStorage.setItem('refresh_token', 'stored-rt')

      vi.resetModules()
      const fresh = await import('../client')
      expect(fresh.api.isAuthenticated).toBe(true)
    })
  })

  describe('request', () => {
    it('should make GET request with auth header', async () => {
      const mockResponse = { data: 'test' }
      globalThis.fetch = vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: () => Promise.resolve(mockResponse),
      })

      ApiClientModule.api.setTokens('my-token', 'my-refresh')
      const result = await ApiClientModule.api.get('/test')

      expect(result).toEqual(mockResponse)
      expect(globalThis.fetch).toHaveBeenCalledWith(
        '/api/v1/test',
        expect.objectContaining({
          headers: expect.objectContaining({
            Authorization: 'Bearer my-token',
            'Content-Type': 'application/json',
          }),
        }),
      )
    })

    it('should make POST request with body', async () => {
      globalThis.fetch = vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ ok: true }),
      })

      await ApiClientModule.api.post('/submit', { name: 'test' })

      expect(globalThis.fetch).toHaveBeenCalledWith(
        '/api/v1/submit',
        expect.objectContaining({
          method: 'POST',
          body: JSON.stringify({ name: 'test' }),
        }),
      )
    })

    it('should throw on non-ok response', async () => {
      globalThis.fetch = vi.fn().mockResolvedValue({
        ok: false,
        status: 404,
        statusText: 'Not Found',
        json: () => Promise.resolve({ error: 'NotFound', message: 'Resource not found' }),
      })

      await expect(ApiClientModule.api.get('/missing')).rejects.toEqual({
        error: 'NotFound',
        message: 'Resource not found',
        status: 404,
      })
    })

    it('should attempt token refresh on 401', async () => {
      let callCount = 0
      globalThis.fetch = vi.fn().mockImplementation((url: string) => {
        callCount++
        if (url.includes('/auth/refresh')) {
          return Promise.resolve({
            ok: true,
            json: () => Promise.resolve({
              access_token: 'new-at',
              refresh_token: 'new-rt',
            }),
          })
        }
        // First call returns 401, retry returns 200
        if (callCount === 1) {
          return Promise.resolve({
            ok: false,
            status: 401,
            statusText: 'Unauthorized',
            json: () => Promise.resolve({ error: 'Unauthorized', message: 'Token expired' }),
          })
        }
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ data: 'success' }),
        })
      })

      ApiClientModule.api.setTokens('old-at', 'old-rt')
      const result = await ApiClientModule.api.get('/protected')

      expect(result).toEqual({ data: 'success' })
      // Should have called: original request, refresh, retry
      expect(globalThis.fetch).toHaveBeenCalledTimes(3)
    })
  })
})
