import { createRouter, createWebHistory, type RouteRecordRaw, type RouterHistory } from 'vue-router'
import { api } from '@/api/client'
import { useAuthStore } from '@/stores/auth'

let restorePromise: Promise<void> | null = null
// Latched separately from restorePromise, which only exists while a restore is
// in flight. Without this the guard re-ran tryRestore on every navigation, so
// each settings tab — they are sibling routes — cost another GET /auth/me.
let authRestored = false

async function ensureAuthRestored() {
  if (!api.isAuthenticated) {
    // Signing out drops the tokens; a later sign-in has to restore again.
    authRestored = false
    return
  }
  if (authRestored) return
  if (!restorePromise) {
    const auth = useAuthStore()
    if (typeof auth.tryRestore !== 'function') return
    restorePromise = auth
      .tryRestore()
      .then(() => {
        // A failed restore clears the tokens, so isAuthenticated turns this
        // into an early return above rather than a retry loop.
        authRestored = true
      })
      .finally(() => {
        restorePromise = null
      })
  }
  await restorePromise
}

const routes: RouteRecordRaw[] = [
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
      component: () => import('@/views/SettingsView.vue'),
      meta: { auth: true },
      redirect: '/settings/account',
      children: [
        { path: 'account',       name: 'settings-account',       component: () => import('@/views/settings/AccountPanel.vue') },
        { path: 'appearance',    name: 'settings-appearance',    component: () => import('@/views/settings/AppearancePanel.vue') },
        { path: 'mailbox',       name: 'settings-mailbox',       component: () => import('@/views/settings/MailboxPanel.vue') },
        { path: 'composition',   name: 'settings-composition',   component: () => import('@/views/settings/CompositionPanel.vue') },
        { path: 'notifications', name: 'settings-notifications', component: () => import('@/views/settings/NotificationsPanel.vue') },
        { path: 'filters',       name: 'settings-filters',       component: () => import('@/views/settings/FiltersPanel.vue') },
        { path: 'language',      name: 'settings-language',      component: () => import('@/views/settings/LanguagePanel.vue') },
        { path: 'privacy',       name: 'settings-privacy',       component: () => import('@/views/settings/PrivacyPanel.vue') },
        { path: 'sessions',      name: 'settings-sessions',      component: () => import('@/views/settings/SessionsPanel.vue') },
      ],
    },
    {
      path: '/dev/apply',
      name: 'dev-apply',
      component: () => import('@/views/dev/DevApplyView.vue'),
      meta: { auth: true },
    },
    {
      path: '/dev',
      meta: { auth: true },
      component: () => import('@/views/dev/DevShell.vue'),
      children: [
        { path: '',          name: 'dev-overview',  component: () => import('@/views/dev/DevOverviewView.vue') },
        { path: 'mailboxes', name: 'dev-mailboxes', component: () => import('@/views/dev/DevMailboxesView.vue') },
        { path: 'tokens',    name: 'dev-tokens',    component: () => import('@/views/dev/DevTokensView.vue') },
        { path: 'logs',      name: 'dev-logs',      component: () => import('@/views/dev/DevLogsView.vue') },
        { path: 'docs',      name: 'dev-docs',      component: () => import('@/views/dev/DevDocsView.vue') },
      ],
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
          path: 'approvals',
          name: 'admin-approvals',
          component: () => import('@/views/admin/DevApprovalsView.vue'),
        },
        {
          path: 'developers',
          name: 'admin-developers',
          component: () => import('@/views/admin/DevelopersView.vue'),
        },
        {
          path: 'mailboxes',
          name: 'admin-mailboxes',
          component: () => import('@/views/admin/MailboxGovernanceView.vue'),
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
]

export function createAppRouter(history: RouterHistory) {
  const router = createRouter({ history, routes })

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

  return router
}

const router = createAppRouter(createWebHistory(import.meta.env.BASE_URL))

export default router
