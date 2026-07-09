import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { User } from '@/types'
import { api } from '@/api/client'
import * as authApi from '@/api/auth'
import { useEmailStore } from '@/stores/email'
import { useUiStore } from '@/stores/ui'
import { useSettings } from '@/composables/useSettings'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<User | null>(null)
  const loading = ref(false)

  function resetSessionState() {
    useEmailStore().reset()
    useUiStore().reset()
    useSettings().reset()
  }

  const isLoggedIn = computed(() => !!user.value)
  const displayName = computed(() => user.value?.display_name ?? user.value?.username ?? '')
  const userEmail = computed(() => user.value?.email ?? '')
  const initials = computed(() => {
    const name = displayName.value
    if (!name) return '?'
    const parts = name.split(/\s+/)
    if (parts.length >= 2) return (parts[0]![0]! + parts[1]![0]!).toUpperCase()
    return name.slice(0, 2).toUpperCase()
  })

  async function login(username: string, password: string) {
    loading.value = true
    try {
      await authApi.login({ username, password })
      resetSessionState()
      await fetchUser()
      if (user.value) await useSettings().ensureLoaded()
    } finally {
      loading.value = false
    }
  }

  async function register(username: string, password: string, displayName: string) {
    loading.value = true
    try {
      await authApi.register({ username, password, display_name: displayName })
      resetSessionState()
      await fetchUser()
      if (user.value) await useSettings().ensureLoaded()
    } finally {
      loading.value = false
    }
  }

  async function fetchUser() {
    try {
      user.value = await authApi.getMe()
    } catch {
      user.value = null
    }
  }

  async function logout() {
    await authApi.logout()
    user.value = null
    resetSessionState()
  }

  async function tryRestore() {
    if (!api.isAuthenticated) return
    await fetchUser()
    if (!user.value) {
      api.clearTokens()
      resetSessionState()
      return
    }
    await useSettings().ensureLoaded()
  }

  return {
    user,
    loading,
    isLoggedIn,
    displayName,
    userEmail,
    initials,
    login,
    register,
    fetchUser,
    logout,
    tryRestore,
  }
})
