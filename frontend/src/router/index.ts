import { createRouter, createWebHistory } from 'vue-router'
import { api } from '@/api/client'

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
      path: '/',
      redirect: '/mail/inbox',
    },
    {
      path: '/:pathMatch(.*)*',
      redirect: '/mail/inbox',
    },
  ],
})

router.beforeEach((to) => {
  if (to.meta.auth && !api.isAuthenticated) {
    return { name: 'login' }
  }
  if (to.meta.guest && api.isAuthenticated) {
    return { name: 'mail', params: { folder: 'inbox' } }
  }
})

export default router
