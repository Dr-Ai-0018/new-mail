import { createRouter, createWebHistory } from 'vue-router'
import { api } from '@/api/client'
import { useAuthStore } from '@/stores/auth'

let restorePromise: Promise<void> | null = null

async function ensureAuthRestored() {
  if (!api.isAuthenticated) return
  if (!restorePromise) {
    const auth = useAuthStore()
    if (typeof auth.tryRestore !== 'function') return
    restorePromise = auth.tryRestore().finally(() => {
      restorePromise = null
    })
  }
  await restorePromise
}

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    {
      path: '/login',
      name: 'login',
      component: () => import('@/views/LoginView.vue'),
      meta: { guest: true },
    },
    {
      path: '/register',
      name: 'register',
      component: () => import('@/views/RegisterView.vue'),
      meta: { guest: true },
    },
    {
      path: '/mail/:folder?',
      name: 'mail',
      component: () => import('@/views/MailboxView.vue'),
      meta: { auth: true },
    },
    {
      path: '/settings',
      name: 'settings',
      component: () => import('@/views/SettingsView.vue'),
      meta: { auth: true },
    },
    {
      path: '/admin',
      meta: { auth: true, admin: true },
      component: () => import('@/views/admin/AdminShell.vue'),
      children: [
        {
          path: '',
          name: 'admin-dashboard',
          component: () => import('@/views/admin/DashboardView.vue'),
        },
        {
          path: 'users',
          name: 'admin-users',
          component: () => import('@/views/admin/UserListView.vue'),
        },
        {
          path: 'config',
          name: 'admin-config',
          component: () => import('@/views/admin/SystemConfigView.vue'),
        },
        {
          path: 'audit',
          name: 'admin-audit',
          component: () => import('@/views/admin/AuditLogView.vue'),
        },
      ],
    },
    {
      path: '/',
      redirect: '/mail/inbox',
    },
    {
      path: '/:pathMatch(.*)*',
      redirect: '/mail/inbox',
    },
  ],
})

router.beforeEach(async (to) => {
  await ensureAuthRestored()
  if (to.meta.auth && !api.isAuthenticated) {
    return { name: 'login' }
  }
  if (to.meta.guest && api.isAuthenticated) {
    return { name: 'mail', params: { folder: 'inbox' } }
  }
  if (to.meta.admin) {
    const auth = useAuthStore()
    if (!auth.user && api.isAuthenticated) {
      await auth.fetchUser()
    }
    if (!auth.user?.is_admin) {
      return { name: 'mail', params: { folder: 'inbox' } }
    }
  }
})

export default router
