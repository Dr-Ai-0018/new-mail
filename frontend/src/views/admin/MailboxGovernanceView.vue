<script setup lang="ts">
import { onMounted, ref } from 'vue'
import * as adminApi from '@/api/admin'
import type { AdminManagedMailbox } from '@/api/admin'

const mailboxes = ref<AdminManagedMailbox[]>([])
const total = ref(0)
const loading = ref(true)
const error = ref('')
const endpointMissing = ref(false)
const ownerFilter = ref('')
const statusFilter = ref('')

const dialog = ref<{ mode: 'suspend' | 'delete'; mb: AdminManagedMailbox } | null>(null)
const submitting = ref(false)
const actionError = ref('')

async function load() {
  loading.value = true
  error.value = ''
  try {
    const owner = ownerFilter.value.trim() ? Number(ownerFilter.value.trim()) : undefined
    const data = await adminApi.listManagedMailboxes({
      owner: Number.isFinite(owner) ? owner : undefined,
      status: statusFilter.value || undefined,
    })
    mailboxes.value = data.mailboxes
    total.value = data.total
    endpointMissing.value = false
  } catch (e: unknown) {
    const status = (e as { status?: number })?.status
    if (status === 404 || status === 405) {
      endpointMissing.value = true
    } else {
      error.value = (e as { message?: string })?.message || 'Failed to load mailboxes.'
    }
  } finally {
    loading.value = false
  }
}

onMounted(load)

async function resume(mb: AdminManagedMailbox) {
  actionError.value = ''
  try {
    await adminApi.updateManagedMailbox(mb.id, { status: 'active' })
    await load()
  } catch (e: unknown) {
    error.value = (e as { message?: string })?.message || 'Failed to resume mailbox.'
  }
}

async function submit() {
  if (!dialog.value) return
  const { mode, mb } = dialog.value
  submitting.value = true
  actionError.value = ''
  try {
    if (mode === 'suspend') {
      await adminApi.updateManagedMailbox(mb.id, { status: 'suspended' })
    } else {
      await adminApi.deleteManagedMailbox(mb.id)
    }
    dialog.value = null
    await load()
  } catch (e: unknown) {
    actionError.value = (e as { message?: string })?.message || 'Action failed.'
  } finally {
    submitting.value = false
  }
}

function formatDate(dateStr: string): string {
  return new Date(dateStr).toLocaleDateString([], { year: 'numeric', month: 'short', day: 'numeric' })
}
</script>

<template>
  <div class="mg">
    <div class="mg-head">
      <h1 class="mg-title">Managed Mailboxes</h1>
      <div v-if="!endpointMissing && !loading" class="mg-count">{{ total }} total</div>
    </div>

    <div v-if="endpointMissing" class="mg-banner">
      Mailbox governance endpoints (<code>GET/PATCH/DELETE /admin/managed-mailboxes</code>) land with S17.1.
      Developer-owned mailboxes keep working through the Dev API meanwhile.
    </div>

    <template v-else>
      <div class="mg-filters">
        <input
          v-model="ownerFilter"
          class="mg-filter-input"
          placeholder="Filter by owner user ID"
          @keydown.enter="load"
        />
        <select v-model="statusFilter" class="mg-filter-input mg-filter-select" @change="load">
          <option value="">All statuses</option>
          <option value="active">active</option>
          <option value="suspended">suspended</option>
        </select>
        <button class="mg-btn" @click="load">Filter</button>
      </div>

      <div v-if="error" class="mg-alert">{{ error }}</div>

      <div v-if="loading" class="mg-loading">
        <div v-for="i in 4" :key="i" class="mg-skeleton" />
      </div>

      <div v-else-if="mailboxes.length === 0" class="mg-empty">No managed mailboxes found.</div>

      <table v-else class="mg-table">
        <thead>
          <tr><th>Address</th><th>Label</th><th>Owner</th><th>Status</th><th>Created</th><th>Actions</th></tr>
        </thead>
        <tbody>
          <tr v-for="mb in mailboxes" :key="mb.id" :class="{ suspended: mb.status === 'suspended' }">
            <td class="mg-addr">{{ mb.address }}</td>
            <td>{{ mb.label || '—' }}</td>
            <td>{{ mb.ownerUsername || `User #${mb.ownerUserId}` }}</td>
            <td><span class="mg-badge" :class="mb.status">{{ mb.status }}</span></td>
            <td class="mg-date">{{ formatDate(mb.createdAt) }}</td>
            <td class="mg-actions">
              <button v-if="mb.status === 'active'" class="warn" @click="dialog = { mode: 'suspend', mb }">Suspend…</button>
              <button v-else @click="resume(mb)">Resume</button>
              <button class="warn" @click="dialog = { mode: 'delete', mb }">Delete…</button>
            </td>
          </tr>
        </tbody>
      </table>
    </template>

    <Teleport to="body">
      <Transition name="overlay">
        <div v-if="dialog" class="mg-overlay" @click.self="dialog = null">
          <div class="mg-dialog">
            <template v-if="dialog.mode === 'suspend'">
              <h3>Suspend mailbox</h3>
              <p>
                Suspend <strong>{{ dialog.mb.address }}</strong>?
                It stops sending and receiving until resumed.
              </p>
            </template>
            <template v-else>
              <h3>Delete mailbox</h3>
              <p>
                Permanently delete <strong>{{ dialog.mb.address }}</strong> and all mail in it?
                This cannot be undone.
              </p>
            </template>
            <div class="mg-dialog-actions">
              <button class="mg-btn" :disabled="submitting" @click="dialog = null">Cancel</button>
              <button class="mg-btn danger" :disabled="submitting" @click="submit">
                {{ submitting ? 'Working…' : dialog.mode === 'suspend' ? 'Suspend' : 'Delete forever' }}
              </button>
            </div>
            <p v-if="actionError" class="mg-action-error">{{ actionError }}</p>
          </div>
        </div>
      </Transition>
    </Teleport>
  </div>
</template>

<style scoped>
.mg {
  max-width: 960px;
  margin: 0 auto;
  padding: 36px 40px;
  position: relative;
  z-index: 1;
}
.mg-head {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 20px;
}
.mg-title {
  font-size: 22px;
  font-weight: 680;
  color: var(--c-t0);
  letter-spacing: -0.4px;
}
.mg-count {
  font-size: 12px;
  color: var(--c-t3);
  background: var(--c-bg3);
  padding: 3px 10px;
  border-radius: 20px;
  border: 1px solid var(--c-border);
}

.mg-banner {
  padding: 14px 16px;
  border: 1px solid rgba(217, 168, 61, 0.35);
  border-radius: 10px;
  background: rgba(217, 168, 61, 0.08);
  color: var(--c-t1);
  font-size: 12.5px;
  line-height: 1.7;
}
.mg-banner code {
  font-family: var(--mono);
  font-size: 11.5px;
  background: var(--c-bg3);
  padding: 1px 5px;
  border-radius: 4px;
}

.mg-filters {
  display: flex;
  gap: 8px;
  margin-bottom: 16px;
}
.mg-filter-input {
  height: 32px;
  padding: 0 12px;
  border: 1px solid var(--c-border);
  border-radius: 8px;
  background: var(--c-input);
  color: var(--c-t0);
  font-size: 12.5px;
  font-family: var(--font);
  outline: none;
  width: 220px;
}
.mg-filter-input:focus { border-color: var(--c-primary); }
.mg-filter-select { width: 140px; }

.mg-alert {
  margin-bottom: 16px;
  padding: 12px 14px;
  border: 1px solid rgba(229, 72, 77, 0.18);
  border-radius: 10px;
  background: rgba(229, 72, 77, 0.08);
  color: var(--c-danger);
  font-size: 12.5px;
}

.mg-loading { display: flex; flex-direction: column; gap: 10px; }
.mg-skeleton {
  height: 48px;
  border-radius: 10px;
  background: var(--c-bg3);
  animation: pulse 1.5s ease-in-out infinite;
}
@keyframes pulse {
  0%, 100% { opacity: 0.4; }
  50% { opacity: 0.7; }
}

.mg-empty {
  padding: 48px;
  text-align: center;
  color: var(--c-t3);
  font-size: 13.5px;
}

.mg-table { width: 100%; border-collapse: collapse; }
.mg-table th {
  text-align: left;
  font-size: 10.5px;
  font-weight: 600;
  color: var(--c-t3);
  text-transform: uppercase;
  letter-spacing: 0.6px;
  padding: 8px 12px;
  border-bottom: 1px solid var(--c-border);
}
.mg-table td {
  padding: 11px 12px;
  border-bottom: 1px solid var(--c-border);
  font-size: 12.5px;
  color: var(--c-t1);
}
.mg-table tr:hover td { background: var(--c-hover); }
.mg-table tr.suspended td { opacity: 0.55; }
.mg-addr { font-family: var(--mono); font-size: 12px; color: var(--c-t0); }
.mg-date { white-space: nowrap; color: var(--c-t3); font-size: 12px; }

.mg-badge {
  display: inline-block;
  padding: 2px 9px;
  border-radius: 12px;
  font-size: 11px;
  font-weight: 560;
}
.mg-badge.active { background: rgba(48, 164, 108, 0.12); color: #2f9e63; }
.mg-badge.suspended { background: rgba(229, 72, 77, 0.1); color: var(--c-danger); }

.mg-actions { display: flex; gap: 6px; }
.mg-actions button {
  height: 24px;
  padding: 0 10px;
  border: 1px solid var(--c-border);
  border-radius: 6px;
  background: transparent;
  color: var(--c-t2);
  font-size: 11px;
  font-family: var(--font);
  cursor: pointer;
}
.mg-actions button:hover { color: var(--c-t0); background: var(--c-hover); }
.mg-actions button.warn { color: var(--c-danger); border-color: rgba(229, 72, 77, 0.3); }

.mg-btn {
  height: 32px;
  padding: 0 14px;
  border: 1px solid var(--c-border);
  border-radius: 8px;
  background: transparent;
  color: var(--c-t1);
  font-size: 12px;
  font-weight: 540;
  font-family: var(--font);
  cursor: pointer;
}
.mg-btn:disabled { opacity: 0.5; cursor: default; }
.mg-btn.danger { background: var(--c-danger); border-color: transparent; color: #fff; }

.mg-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.4);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: var(--z-overlay, 200);
}
.mg-dialog {
  width: 400px;
  max-width: calc(100vw - 48px);
  background: var(--c-bg2);
  border: 1px solid var(--c-border);
  border-radius: 14px;
  padding: 22px 24px;
  box-shadow: var(--c-card-shadow2);
}
.mg-dialog h3 { font-size: 15px; font-weight: 660; color: var(--c-t0); margin-bottom: 8px; }
.mg-dialog p { font-size: 12.5px; color: var(--c-t2); line-height: 1.6; margin-bottom: 12px; }
.mg-dialog-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 18px;
}
.mg-action-error { margin-top: 10px; color: var(--c-danger); font-size: 12px; }

.overlay-enter-active, .overlay-leave-active { transition: opacity 0.15s; }
.overlay-enter-from, .overlay-leave-to { opacity: 0; }
</style>
