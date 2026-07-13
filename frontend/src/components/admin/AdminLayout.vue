<script setup lang="ts">
import { onMounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useAdminStore } from '@/stores/admin'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()
const admin = useAdminStore()

const navItems = [
  { key: 'dashboard', label: 'Overview', path: '/admin' },
  { key: 'users', label: 'Users', path: '/admin/users' },
  { key: 'approvals', label: 'Dev Approvals', path: '/admin/approvals', badge: true },
  { key: 'developers', label: 'Developers', path: '/admin/developers' },
  { key: 'mailboxes', label: 'Mailboxes', path: '/admin/mailboxes' },
  { key: 'config', label: 'Config', path: '/admin/config' },
  { key: 'audit', label: 'Audit Log', path: '/admin/audit' },
]

onMounted(() => {
  admin.fetchDevPendingCount()
})

function isActive(item: { path: string }) {
  if (item.path === '/admin') return route.path === '/admin'
  return route.path.startsWith(item.path)
}

function goBack() {
  router.push('/mail/inbox')
}
</script>

<template>
  <div class="admin-layout">
    <aside class="admin-sidebar">
      <div class="admin-logo" @click="goBack">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
          <polyline points="15 18 9 12 15 6" />
        </svg>
        <span>Back to Mail</span>
      </div>

      <div class="admin-title">Admin</div>

      <nav class="admin-nav">
        <router-link
          v-for="item in navItems"
          :key="item.key"
          :to="item.path"
          class="admin-nav-item"
          :class="{ active: isActive(item) }"
        >
          <span>{{ item.label }}</span>
          <span
            v-if="item.badge && (admin.devPendingCount ?? 0) > 0"
            class="admin-nav-badge"
          >{{ admin.devPendingCount }}</span>
        </router-link>
      </nav>

      <div class="admin-spacer" />

      <div class="admin-user">
        <div class="admin-user-avatar">{{ auth.initials }}</div>
        <div class="admin-user-info">
          <div class="admin-user-name">{{ auth.displayName }}</div>
          <div class="admin-user-role">Administrator</div>
        </div>
      </div>
    </aside>

    <main class="admin-main">
      <slot />
    </main>
  </div>
</template>

<style scoped>
.admin-layout {
  display: flex;
  width: 100%;
  height: 100vh;
  overflow: hidden;
}

.admin-sidebar {
  width: 220px;
  background: var(--c-bg2);
  border-right: 1px solid var(--c-border);
  display: flex;
  flex-direction: column;
  padding: 16px 0;
  flex-shrink: 0;
}

.admin-logo {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 0 16px;
  margin-bottom: 20px;
  cursor: pointer;
  color: var(--c-t2);
  font-size: 12.5px;
  font-weight: 480;
  transition: color 0.1s;
}
.admin-logo:hover {
  color: var(--c-t0);
}
.admin-logo svg {
  width: 16px;
  height: 16px;
}

.admin-title {
  padding: 0 20px;
  font-size: 18px;
  font-weight: 660;
  color: var(--c-t0);
  letter-spacing: -0.3px;
  margin-bottom: 18px;
}

.admin-nav {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 0 8px;
}

.admin-nav-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 9px 14px;
  border-radius: 8px;
  font-size: 13px;
  font-weight: 460;
  color: var(--c-t2);
  text-decoration: none;
  transition: background 0.1s, color 0.1s;
}
.admin-nav-item:hover {
  background: var(--c-hover);
  color: var(--c-t0);
}
.admin-nav-item.active {
  background: var(--c-primary-soft);
  color: var(--c-primary-text);
  font-weight: 540;
}

.admin-nav-badge {
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  border-radius: 9px;
  background: var(--c-primary);
  color: #fff;
  font-size: 10.5px;
  font-weight: 640;
  display: flex;
  align-items: center;
  justify-content: center;
  font-variant-numeric: tabular-nums;
}

.admin-spacer {
  flex: 1;
}

.admin-user {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 16px;
  margin: 0 8px;
  border-top: 1px solid var(--c-border);
}
.admin-user-avatar {
  width: 30px;
  height: 30px;
  border-radius: 50%;
  background: var(--c-gradient3);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 11px;
  font-weight: 640;
  color: var(--c-primary-text);
  flex-shrink: 0;
}
.admin-user-info {
  min-width: 0;
}
.admin-user-name {
  font-size: 12.5px;
  font-weight: 540;
  color: var(--c-t0);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.admin-user-role {
  font-size: 10.5px;
  color: var(--c-t3);
}

.admin-main {
  flex: 1;
  overflow-y: auto;
  background: var(--c-bg);
  position: relative;
}
.admin-main::after {
  content: '';
  position: absolute;
  inset: 0;
  background: var(--c-gradient);
  pointer-events: none;
}
</style>
