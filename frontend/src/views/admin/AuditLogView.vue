<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useAdminStore } from '@/stores/admin'

const admin = useAdminStore()
const actionFilter = ref('')

onMounted(() => {
  admin.fetchAuditLogs()
})

function handleActionFilter() {
  admin.fetchAuditLogs({ action: actionFilter.value || undefined, offset: 0 })
}

function goToPage(offset: number) {
  admin.fetchAuditLogs({ offset })
}

const currentPage = () => Math.floor((admin.auditParams.offset ?? 0) / (admin.auditParams.limit ?? 50)) + 1
const totalPages = () => Math.ceil(admin.auditTotal / (admin.auditParams.limit ?? 50))

function formatDateTime(dateStr: string): string {
  return new Date(dateStr).toLocaleString([], {
    year: 'numeric', month: 'short', day: 'numeric',
    hour: '2-digit', minute: '2-digit',
  })
}

function actionColor(action: string): string {
  if (action.includes('login')) return 'blue'
  if (action.includes('delete') || action.includes('disable')) return 'red'
  if (action.includes('admin') || action.includes('config')) return 'purple'
  if (action.includes('password')) return 'orange'
  return 'gray'
}
</script>

<template>
  <div class="al">
    <h1 class="al-title">Audit Log</h1>

    <div class="al-filters">
      <select v-model="actionFilter" class="al-select" @change="handleActionFilter">
        <option value="">All actions</option>
        <option value="login">Login</option>
        <option value="login_failed">Login failed</option>
        <option value="password_change">Password change</option>
        <option value="account_delete">Account delete</option>
        <option value="admin_user_update">Admin: user update</option>
        <option value="admin_config_update">Admin: config update</option>
      </select>
    </div>

    <div v-if="admin.auditError" class="al-alert">
      {{ admin.auditError }}
    </div>

    <div v-if="admin.auditLoading" class="al-loading">
      <div v-for="i in 5" :key="i" class="al-row-skeleton" />
    </div>

    <div v-else-if="admin.auditLogs.length === 0" class="al-empty">
      No audit logs found
    </div>

    <div v-else class="al-list">
      <div v-for="log in admin.auditLogs" :key="log.id" class="al-item">
        <div class="al-item-left">
          <span class="al-action-badge" :data-color="actionColor(log.action)">{{ log.action }}</span>
          <span v-if="log.userId" class="al-user">User #{{ log.userId }}</span>
        </div>
        <div class="al-item-right">
          <span v-if="log.ip" class="al-ip">{{ log.ip }}</span>
          <span class="al-time">{{ formatDateTime(log.createdAt) }}</span>
        </div>
      </div>
    </div>

    <div v-if="totalPages() > 1" class="al-pagination">
      <button :disabled="currentPage() <= 1" @click="goToPage((currentPage() - 2) * (admin.auditParams.limit ?? 50))">Prev</button>
      <span>Page {{ currentPage() }} of {{ totalPages() }}</span>
      <button :disabled="currentPage() >= totalPages()" @click="goToPage(currentPage() * (admin.auditParams.limit ?? 50))">Next</button>
    </div>
  </div>
</template>

<style scoped>
.al {
  max-width: 900px;
  margin: 0 auto;
  padding: 36px 40px;
  position: relative;
  z-index: 1;
}
.al-title {
  font-size: 22px;
  font-weight: 680;
  color: var(--c-t0);
  margin-bottom: 20px;
}
.al-filters {
  margin-bottom: 18px;
}
.al-select {
  height: 34px;
  padding: 0 12px;
  border: 1px solid var(--c-border);
  border-radius: 7px;
  background: var(--c-input);
  color: var(--c-t0);
  font-size: 12.5px;
  font-family: var(--font);
  outline: none;
  cursor: pointer;
}

.al-alert {
  margin-bottom: 16px;
  padding: 12px 14px;
  border: 1px solid rgba(229, 72, 77, 0.18);
  border-radius: 10px;
  background: rgba(229, 72, 77, 0.08);
  color: var(--c-danger);
  font-size: 12.5px;
}

.al-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.al-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 14px;
  border-radius: 8px;
  transition: background 0.08s;
}
.al-item:hover {
  background: var(--c-hover);
}
.al-item-left {
  display: flex;
  align-items: center;
  gap: 10px;
}
.al-item-right {
  display: flex;
  align-items: center;
  gap: 12px;
}

.al-action-badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 4px;
  font-size: 11px;
  font-weight: 540;
  font-family: var(--mono);
}
.al-action-badge[data-color="blue"] { background: rgba(59, 130, 246, 0.08); color: #3b82f6; }
.al-action-badge[data-color="red"] { background: rgba(229, 72, 77, 0.08); color: var(--c-danger); }
.al-action-badge[data-color="purple"] { background: var(--c-primary-soft); color: var(--c-primary-text); }
.al-action-badge[data-color="orange"] { background: rgba(245, 158, 11, 0.08); color: #f59e0b; }
.al-action-badge[data-color="gray"] { background: var(--c-bg3); color: var(--c-t2); }

.al-user {
  font-size: 12.5px;
  color: var(--c-t1);
  font-weight: 480;
}
.al-ip {
  font-size: 11px;
  color: var(--c-t3);
  font-family: var(--mono);
}
.al-time {
  font-size: 11.5px;
  color: var(--c-t3);
  white-space: nowrap;
}

.al-loading, .al-empty {
  padding: 40px;
  text-align: center;
  color: var(--c-t3);
  font-size: 13px;
}
.al-row-skeleton {
  height: 42px;
  border-radius: 8px;
  background: var(--c-bg3);
  animation: pulse 1.5s ease-in-out infinite;
  margin-bottom: 4px;
}
.al-pagination {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  padding: 18px 0;
  font-size: 12px;
  color: var(--c-t3);
}
.al-pagination button {
  height: 28px;
  padding: 0 12px;
  border: 1px solid var(--c-border);
  border-radius: 6px;
  background: var(--c-bg2);
  color: var(--c-t2);
  font-size: 12px;
  font-family: var(--font);
  cursor: pointer;
}
.al-pagination button:disabled { opacity: 0.4; cursor: default; }

@keyframes pulse {
  0%, 100% { opacity: 0.4; }
  50% { opacity: 0.7; }
}
</style>
