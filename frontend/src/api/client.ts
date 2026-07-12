import type { ApiError } from '@/types'

const BASE_URL = '/api/v1'

class ApiClient {
  private accessToken: string | null = null
  private refreshToken: string | null = null
  private refreshPromise: Promise<boolean> | null = null

  constructor() {
    this.accessToken = localStorage.getItem('access_token')
    this.refreshToken = localStorage.getItem('refresh_token')
  }

  setTokens(access: string, refresh: string) {
    this.accessToken = access
    this.refreshToken = refresh
    localStorage.setItem('access_token', access)
    localStorage.setItem('refresh_token', refresh)
  }

  clearTokens() {
    this.accessToken = null
    this.refreshToken = null
    localStorage.removeItem('access_token')
    localStorage.removeItem('refresh_token')
  }

  get isAuthenticated(): boolean {
    return !!this.accessToken
  }

  private async doRefresh(): Promise<boolean> {
    if (!this.refreshToken) return false
    try {
      const res = await fetch(`${BASE_URL}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: this.refreshToken }),
      })
      if (!res.ok) return false
      const data = await res.json()
      this.setTokens(data.access_token, data.refresh_token)
      return true
    } catch {
      return false
    }
  }

  private async refreshIfNeeded(): Promise<boolean> {
    if (!this.refreshPromise) {
      this.refreshPromise = this.doRefresh().finally(() => {
        this.refreshPromise = null
      })
    }
    return this.refreshPromise
  }

  async request<T>(path: string, options: RequestInit = {}): Promise<T> {
    const url = `${BASE_URL}${path}`
    const headers: Record<string, string> = {
      ...(options.headers as Record<string, string> | undefined),
    }

    if (!(options.body instanceof FormData)) {
      headers['Content-Type'] = 'application/json'
    }

    if (this.accessToken) {
      headers['Authorization'] = `Bearer ${this.accessToken}`
    }

    let res = await fetch(url, { ...options, headers })

    if (res.status === 401 && this.refreshToken) {
      const refreshed = await this.refreshIfNeeded()
      if (refreshed) {
        headers['Authorization'] = `Bearer ${this.accessToken}`
        res = await fetch(url, { ...options, headers })
      } else {
        this.clearTokens()
        window.location.href = '/login'
        throw new Error('Session expired')
      }
    }

    if (!res.ok) {
      const body = await res.json().catch(() => null)
      const err: ApiError & { status: number } = {
        ...(body ?? { error: 'UnknownError', message: res.statusText }),
        status: res.status,
      }
      throw err
    }

    return res.json()
  }

  get<T>(path: string) {
    return this.request<T>(path)
  }

  async fetchWithAuth(path: string, options: RequestInit = {}): Promise<Response> {
    const url = `${BASE_URL}${path}`
    const headers = new Headers(options.headers ?? {})
    if (this.accessToken) {
      headers.set('Authorization', `Bearer ${this.accessToken}`)
    }

    let res = await fetch(url, { ...options, headers })
    if (res.status === 401 && this.refreshToken) {
      const refreshed = await this.refreshIfNeeded()
      if (refreshed && this.accessToken) {
        headers.set('Authorization', `Bearer ${this.accessToken}`)
        res = await fetch(url, { ...options, headers })
      } else {
        this.clearTokens()
        window.location.href = '/login'
        throw new Error('Session expired')
      }
    }
    return res
  }

  post<T>(path: string, body?: unknown) {
    return this.request<T>(path, {
      method: 'POST',
      body: body != null ? JSON.stringify(body) : undefined,
    })
  }

  patch<T>(path: string, body?: unknown) {
    return this.request<T>(path, {
      method: 'PATCH',
      body: body != null ? JSON.stringify(body) : undefined,
    })
  }

  delete<T>(path: string) {
    return this.request<T>(path, { method: 'DELETE' })
  }
}

export const api = new ApiClient()
