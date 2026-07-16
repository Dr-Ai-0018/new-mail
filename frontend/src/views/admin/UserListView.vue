<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useAdminStore } from '@/stores/admin'
import type { AdminUser } from '@/api/admin'

const admin = useAdminStore()
const searchQuery = ref('')
const confirmAction = ref<{ type: string; user: AdminUser; newPassword?: string } | null>(null)

onMounted(() => {
  admin.fetchUsers()
})

function handleSearch() {
  admin.fetchUsers({ q: searchQuery.value, offset: 0 })
}

let searchTimer: ReturnType<typeof setTimeout> | null = null
watch(searchQuery, () => {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(handleSearch, 300)
})

function goToPage(offset: number) {
  admin.fetchUsers({ offset })
}

const currentPage = () => Math.floor((admin.usersParams.offset ?? 0) / (admin.usersParams.limit ?? 20)) + 1
const totalPages = () => Math.ceil(admin.usersTotal / (admin.usersParams.limit ?? 20))

async function toggleActive(user: AdminUser) {
  if (user.isActive) {
    confirmAction.value = { type: 'disable', user }
  } else {
    await admin.updateUser(user.id, { isActive: true })
  }
}

async function toggleAdmin(user: AdminUser) {
  await admin.updateUser(user.id, { isAdmin: !user.isAdmin })
}

async function handleResetPassword(user: AdminUser) {
  confirmAction.value = { type: 'reset-password', user }
}

async function confirmDisable() {
  if (!confirmAction.value) return
  await admin.disableUser(confirmAction.value.user.id)
  confirmAction.value = null
}

async function confirmResetPassword() {
  if (!confirmAction.value) return
  const result = await admin.resetPassword(confirmAction.value.user.id)
  confirmAction.value = { ...confirmAction.value, newPassword: result.temporaryPassword }
}

function formatDate(dateStr: string): string {
  return new Date(dateStr).toLocaleDateString([], { year: 'numeric', month: 'short', day: 'numeric' })
}
</script>

<template>
  <div class="ul">
    <div class="ul-head">
      <h1 class="ul-title">Users</h1>
      <div class="ul-count">{{ admin.usersTotal }} total</div>
    </div>

    <div class="ul-search">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
        <circle cx="11" cy="11" r="8" /><line x1="21" y1="21" x2="16.65" y2="16.65" />
      </svg>
      <input
        v-model="searchQuery"
        placeholder="Search by username, email, or name..."
        class="ul-search-input"
      />
    </div>

    <div v-if="admin.usersError || admin.userActionError" class="ul-alert">
      {{ admin.usersError || admin.userActionError }}
    </div>

    <div v-if="admin.usersLoading" class="ul-loading">
      <div v-for="i in 5" :key="i" class="ul-row-skeleton" />
    </div>

    <div v-else-if="admin.users.length === 0" class="ul-empty">
      No users found
    </div>

    <table v-else class="ul-table">
      <thead>
        <tr>
          <th>User</th>
          <th>Status</th>
          <th>Role</th>
          <th>Joined</th>
          <th>Actions</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="user in admin.users" :key="user.id" :class="{ disabled: !user.isActive }">
          <td class="ul-user-cell">
            <div class="ul-user-avatar">{{ (user.displayName || user.username).slice(0, 2).toUpperCase() }}</div>
            <div>
              <div class="ul-user-name">{{ user.displayName || user.username }}</div>
              <div class="ul-user-email">{{ user.email }}</div>
            </div>
          </td>
          <td>
            <span class="ul-badge" :class="user.isActive ? 'active' : 'inactive'">
              {{ user.isActive ? 'Active' : 'Disabled' }}
            </span>
          </td>
          <td>
            <span class="ul-badge" :class="user.isAdmin ? 'admin' : 'user'">
              {{ user.isAdmin ? 'Admin' : 'User' }}
            </span>
            <span v-if="user.isDeveloper" class="ul-badge dev">Dev</span>
          </td>
          <td class="ul-date">{{ formatDate(user.createdAt) }}</td>
          <td class="ul-actions">
            <button title="Toggle active" @click="toggleActive(user)">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
                <template v-if="user.isActive">
                  <path d="M18.36 6.64a9 9 0 1 1-12.73 0" />
                  <line x1="12" y1="2" x2="12" y2="12" />
                </template>
                <template v-else>
                  <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14" />
                  <polyline points="22 4 12 14.01 9 11.01" />
                </template>
              </svg>
            </button>
            <button title="Toggle admin" @click="toggleAdmin(user)">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
                <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
              </svg>
            </button>
            <button title="Reset password" @click="handleResetPassword(user)">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
                <rect x="3" y="11" width="18" height="11" rx="2" ry="2" /><path d="M7 11V7a5 5 0 0 1 10 0v4" />
              </svg>
            </button>
          </td>
        </tr>
      </tbody>
    </table>

    <!-- Pagination -->
    <div v-if="totalPages() > 1" class="ul-pagination">
      <button :disabled="currentPage() <= 1" @click="goToPage((currentPage() - 2) * (admin.usersParams.limit ?? 20))">Prev</button>
      <span class="ul-page-info">Page {{ currentPage() }} of {{ totalPages() }}</span>
      <button :disabled="currentPage() >= totalPages()" @click="goToPage(currentPage() * (admin.usersParams.limit ?? 20))">Next</button>
    </div>

    <!-- Confirm Dialog -->
    <Teleport to="body">
      <Transition name="overlay">
        <div v-if="confirmAction" class="ul-confirm-overlay" @click.self="confirmAction = null">
          <div class="ul-confirm-dialog">
            <template v-if="confirmAction.type === 'disable'">
              <h3>Disable User</h3>
              <p>Disable <strong>{{ confirmAction.user.username }}</strong>? They will be logged out and unable to sign in.</p>
              <div class="ul-confirm-actions">
                <button class="ul-btn-cancel" @click="confirmAction = null">Cancel</button>
                <button class="ul-btn-danger" @click="confirmDisable">Disable</button>
              </div>
            </template>
            <template v-else-if="confirmAction.type === 'reset-password' && !confirmAction.newPassword">
              <h3>Reset Password</h3>
              <p>Generate a new random password for <strong>{{ confirmAction.user.username }}</strong>?</p>
              <div class="ul-confirm-actions">
                <button class="ul-btn-cancel" @click="confirmAction = null">Cancel</button>
                <button class="ul-btn-primary" @click="confirmResetPassword">Reset</button>
              </div>
            </template>
            <template v-else-if="confirmAction.newPassword">
              <h3>New Password</h3>
              <p>New password for <strong>{{ confirmAction.user.username }}</strong>:</p>
              <code class="ul-password-display">{{ confirmAction.newPassword }}</code>
              <p class="ul-password-hint">Copy this password now. It will not be shown again.</p>
              <div class="ul-confirm-actions">
                <button class="ul-btn-primary" @click="confirmAction = null">Done</button>
              </div>
            </template>
          </div>
        </div>
      </Transition>
    </Teleport>
  </div>
</template>

<style scoped>
.ul {
  max-width: 960px;
  margin: 0 auto;
  padding: 36px 40px;
  position: relative;
  z-index: 1;
}
.ul-head {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 20px;
}
.ul-title {
  font-size: 22px;
  font-weight: 680;
  color: var(--c-t0);
  letter-spacing: -0.4px;
}
.ul-count {
  font-size: 12px;
  color: var(--c-t3);
  background: var(--c-bg3);
  padding: 3px 10px;
  border-radius: 20px;
  border: 1px solid var(--c-border);
}

.ul-search {
  display: flex;
  align-items: center;
  gap: 8px;
  height: 36px;
  padding: 0 12px;
  background: var(--c-input);
  border: 1px solid var(--c-border);
  border-radius: 9px;
  margin-bottom: 18px;
  transition: border-color 0.15s;
}
.ul-search:focus-within {
  border-color: var(--c-primary);
}
.ul-search svg {
  width: 15px;
  height: 15px;
  color: var(--c-t4);
  flex-shrink: 0;
}
.ul-search-input {
  flex: 1;
  border: none;
  background: none;
  outline: none;
  font-size: 13px;
  color: var(--c-t0);
  font-family: var(--font);
}
.ul-search-input::placeholder { color: var(--c-t4); }

.ul-alert {
  margin-bottom: 16px;
  padding: 12px 14px;
  border: 1px solid rgba(229, 72, 77, 0.18);
  border-radius: 10px;
  background: rgba(229, 72, 77, 0.08);
  color: var(--c-danger);
  font-size: 12.5px;
}

.ul-table {
  width: 100%;
  border-collapse: collapse;
}
.ul-table th {
  text-align: left;
  font-size: 10.5px;
  font-weight: 600;
  color: var(--c-t3);
  text-transform: uppercase;
  letter-spacing: 0.6px;
  padding: 8px 12px;
  border-bottom: 1px solid var(--c-border);
}
.ul-table td {
  padding: 12px;
  border-bottom: 1px solid var(--c-border);
  font-size: 13px;
  color: var(--c-t1);
}
.ul-table tr:hover td {
  background: var(--c-hover);
}
.ul-table tr.disabled td {
  opacity: 0.5;
}

.ul-user-cell {
  display: flex;
  align-items: center;
  gap: 10px;
}
.ul-user-avatar {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  background: var(--c-gradient3);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 10px;
  font-weight: 640;
  color: var(--c-primary-text);
  flex-shrink: 0;
}
.ul-user-name {
  font-weight: 520;
  color: var(--c-t0);
}
.ul-user-email {
  font-size: 11.5px;
  color: var(--c-t3);
}

.ul-badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 20px;
  font-size: 11px;
  font-weight: 540;
}
.ul-badge.active { background: var(--c-success-soft); color: var(--c-success); }
.ul-badge.inactive { background: rgba(229, 72, 77, 0.08); color: var(--c-danger); }
.ul-badge.admin { background: var(--c-primary-soft); color: var(--c-primary-text); }
.ul-badge.user { background: var(--c-bg3); color: var(--c-t2); }
.ul-badge.dev { background: rgba(48, 164, 108, 0.12); color: #2f9e63; margin-left: 4px; }

.ul-date {
  font-size: 12px;
  color: var(--c-t3);
  white-space: nowrap;
}

.ul-actions {
  display: flex;
  gap: 4px;
}
.ul-actions button {
  width: 28px;
  height: 28px;
  border-radius: 6px;
  border: 1px solid var(--c-border);
  background: var(--c-bg2);
  color: var(--c-t2);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.1s;
}
.ul-actions button:hover {
  border-color: var(--c-border2);
  color: var(--c-t0);
}
.ul-actions button svg {
  width: 13px;
  height: 13px;
}

.ul-loading {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.ul-row-skeleton {
  height: 56px;
  border-radius: 8px;
  background: var(--c-bg3);
  animation: pulse 1.5s ease-in-out infinite;
}
.ul-empty {
  padding: 60px;
  text-align: center;
  color: var(--c-t3);
  font-size: 14px;
}

.ul-pagination {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  padding: 18px 0;
}
.ul-pagination button {
  height: 30px;
  padding: 0 14px;
  border: 1px solid var(--c-border);
  border-radius: 7px;
  background: var(--c-bg2);
  color: var(--c-t2);
  font-size: 12px;
  font-family: var(--font);
  cursor: pointer;
  transition: all 0.12s;
}
.ul-pagination button:hover:not(:disabled) {
  border-color: var(--c-border2);
  color: var(--c-t0);
}
.ul-pagination button:disabled {
  opacity: 0.4;
  cursor: default;
}
.ul-page-info {
  font-size: 12px;
  color: var(--c-t3);
}

/* Confirm dialog */
.ul-confirm-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.4);
  backdrop-filter: blur(4px);
  z-index: var(--z-overlay, 200);
  display: flex;
  align-items: center;
  justify-content: center;
}
.ul-confirm-dialog {
  width: 400px;
  max-width: calc(100vw - 40px);
  background: var(--c-bg2);
  border: 1px solid var(--c-border2);
  border-radius: 14px;
  box-shadow: var(--c-float-shadow);
  padding: 24px;
}
.ul-confirm-dialog h3 {
  font-size: 16px;
  font-weight: 620;
  color: var(--c-t0);
  margin-bottom: 10px;
}
.ul-confirm-dialog p {
  font-size: 13px;
  color: var(--c-t2);
  margin-bottom: 18px;
  line-height: 1.5;
}
.ul-confirm-actions {
  display: flex;
  gap: 8px;
  justify-content: flex-end;
}
.ul-btn-cancel, .ul-btn-danger, .ul-btn-primary {
  height: 32px;
  padding: 0 16px;
  border-radius: 7px;
  font-size: 12.5px;
  font-weight: 520;
  font-family: var(--font);
  cursor: pointer;
  transition: all 0.12s;
}
.ul-btn-cancel {
  border: 1px solid var(--c-border);
  background: var(--c-bg2);
  color: var(--c-t2);
}
.ul-btn-danger {
  border: none;
  background: var(--c-danger);
  color: #fff;
}
.ul-btn-primary {
  border: none;
  background: var(--c-gradient2);
  color: #fff;
}
.ul-password-display {
  display: block;
  padding: 10px 14px;
  background: var(--c-bg3);
  border: 1px solid var(--c-border);
  border-radius: 8px;
  font-family: var(--mono);
  font-size: 14px;
  color: var(--c-t0);
  letter-spacing: 1px;
  margin-bottom: 8px;
  user-select: all;
}
.ul-password-hint {
  font-size: 11.5px;
  color: var(--c-t3);
  margin-bottom: 14px !important;
}

.overlay-enter-active { transition: opacity 0.2s; }
.overlay-leave-active { transition: opacity 0.15s; }
.overlay-enter-from, .overlay-leave-to { opacity: 0; }

@keyframes pulse {
  0%, 100% { opacity: 0.4; }
  50% { opacity: 0.7; }
}
</style>
