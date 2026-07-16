<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useAdminStore } from '@/stores/admin'
import * as adminApi from '@/api/admin'
import type { DeveloperApplication } from '@/api/admin'

const admin = useAdminStore()

const tab = ref<'pending' | 'history'>('pending')
const pending = ref<DeveloperApplication[]>([])
const history = ref<DeveloperApplication[]>([])
const loading = ref(true)
const error = ref('')
const actionError = ref('')

// modal: { mode: 'approve' | 'reject', app } — quota 默认取申请值,管理员可改写
const dialog = ref<{ mode: 'approve' | 'reject'; app: DeveloperApplication } | null>(null)
const quota = ref(10)
const note = ref('')
const submitting = ref(false)

const historySorted = computed(() =>
  [...history.value].sort((a, b) => (b.reviewedAt ?? '').localeCompare(a.reviewedAt ?? '')),
)

async function load() {
  loading.value = true
  error.value = ''
  try {
    const all = await adminApi.listDevApplications()
    pending.value = all.applications.filter((a) => a.status === 'pending')
    history.value = all.applications.filter((a) => a.status !== 'pending')
    admin.devPendingCount = pending.value.length
  } catch (e: unknown) {
    error.value = (e as { message?: string })?.message || 'Failed to load applications.'
  } finally {
    loading.value = false
  }
}

onMounted(load)

function openApprove(app: DeveloperApplication) {
  actionError.value = ''
  quota.value = app.requestedQuota
  note.value = ''
  dialog.value = { mode: 'approve', app }
}

function openReject(app: DeveloperApplication) {
  actionError.value = ''
  note.value = ''
  dialog.value = { mode: 'reject', app }
}

async function submit() {
  if (!dialog.value) return
  const { mode, app } = dialog.value
  if (mode === 'reject' && !note.value.trim()) {
    actionError.value = 'A rejection note is required.'
    return
  }
  submitting.value = true
  actionError.value = ''
  try {
    if (mode === 'approve') {
      await adminApi.approveDevApplication(app.id, { quota: quota.value, note: note.value.trim() })
    } else {
      await adminApi.rejectDevApplication(app.id, { note: note.value.trim() })
    }
    dialog.value = null
    await load()
  } catch (e: unknown) {
    actionError.value = (e as { message?: string })?.message || 'Action failed.'
  } finally {
    submitting.value = false
  }
}

function formatDate(dateStr: string | null): string {
  if (!dateStr) return '—'
  return new Date(dateStr).toLocaleString([], {
    year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit',
  })
}
</script>

<template>
  <div class="ap">
    <div class="ap-head">
      <h1 class="ap-title">Developer Approvals</h1>
      <div class="ap-tabs">
        <button :class="{ on: tab === 'pending' }" @click="tab = 'pending'">
          Pending<span v-if="pending.length" class="ap-tab-count">{{ pending.length }}</span>
        </button>
        <button :class="{ on: tab === 'history' }" @click="tab = 'history'">History</button>
      </div>
    </div>

    <div v-if="error" class="ap-alert">{{ error }}</div>

    <div v-if="loading" class="ap-loading">
      <div v-for="i in 3" :key="i" class="ap-skeleton" />
    </div>

    <!-- Pending queue -->
    <template v-else-if="tab === 'pending'">
      <div v-if="pending.length === 0" class="ap-empty">
        No pending applications. 🎉
      </div>
      <div v-else class="ap-queue">
        <div v-for="app in pending" :key="app.id" class="ap-card">
          <div class="ap-card-top">
            <div class="ap-card-who">
              <span class="ap-card-user">User #{{ app.userId }}</span>
              <span class="ap-card-meta">applied {{ formatDate(app.createdAt) }}</span>
            </div>
            <span class="ap-quota-chip">wants {{ app.requestedQuota }} mailboxes</span>
          </div>
          <p class="ap-card-reason">{{ app.reason }}</p>
          <div class="ap-card-actions">
            <button class="ap-btn ap-btn-approve" @click="openApprove(app)">Approve…</button>
            <button class="ap-btn ap-btn-reject" @click="openReject(app)">Reject…</button>
          </div>
        </div>
      </div>
    </template>

    <!-- History -->
    <template v-else>
      <div v-if="historySorted.length === 0" class="ap-empty">No reviewed applications yet.</div>
      <table v-else class="ap-table">
        <thead>
          <tr><th>User</th><th>Requested</th><th>Result</th><th>Note</th><th>Reviewed</th></tr>
        </thead>
        <tbody>
          <tr v-for="app in historySorted" :key="app.id">
            <td>User #{{ app.userId }}</td>
            <td>{{ app.requestedQuota }}</td>
            <td>
              <span class="ap-badge" :class="app.status">{{ app.status }}</span>
            </td>
            <td class="ap-note-cell">{{ app.reviewNote || '—' }}</td>
            <td class="ap-date">{{ formatDate(app.reviewedAt) }}</td>
          </tr>
        </tbody>
      </table>
    </template>

    <!-- Approve / Reject dialog -->
    <Teleport to="body">
      <Transition name="overlay">
        <div v-if="dialog" class="ap-overlay" @click.self="dialog = null">
          <div class="ap-dialog">
            <template v-if="dialog.mode === 'approve'">
              <h3>Approve application</h3>
              <p>
                Grant <strong>User #{{ dialog.app.userId }}</strong> a developer account.
                Requested quota: <strong>{{ dialog.app.requestedQuota }}</strong> — the value below is final.
              </p>
              <label class="ap-field-label">Mailbox quota</label>
              <input v-model.number="quota" type="number" min="1" max="1000" class="ap-input" />
              <label class="ap-field-label">Note (optional)</label>
              <textarea v-model="note" rows="2" class="ap-input" placeholder="Visible to the applicant" />
              <div class="ap-dialog-actions">
                <button class="ap-btn" :disabled="submitting" @click="dialog = null">Cancel</button>
                <button
                  class="ap-btn ap-btn-approve"
                  :disabled="submitting || !quota || quota < 1"
                  @click="submit"
                >{{ submitting ? 'Approving…' : `Approve with quota ${quota}` }}</button>
              </div>
            </template>
            <template v-else>
              <h3>Reject application</h3>
              <p>Reject <strong>User #{{ dialog.app.userId }}</strong>'s application. The note is shown to the applicant.</p>
              <label class="ap-field-label">Reason (required)</label>
              <textarea v-model="note" rows="3" class="ap-input" placeholder="Why this application is rejected" />
              <div class="ap-dialog-actions">
                <button class="ap-btn" :disabled="submitting" @click="dialog = null">Cancel</button>
                <button
                  class="ap-btn ap-btn-reject"
                  :disabled="submitting || !note.trim()"
                  @click="submit"
                >{{ submitting ? 'Rejecting…' : 'Reject' }}</button>
              </div>
            </template>
            <p v-if="actionError" class="ap-action-error">{{ actionError }}</p>
          </div>
        </div>
      </Transition>
    </Teleport>
  </div>
</template>

<style scoped>
.ap {
  max-width: 960px;
  margin: 0 auto;
  padding: 36px 40px;
  position: relative;
  z-index: 1;
}
.ap-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 22px;
}
.ap-title {
  font-size: 22px;
  font-weight: 680;
  color: var(--c-t0);
  letter-spacing: -0.4px;
}

.ap-tabs {
  display: flex;
  gap: 4px;
}
.ap-tabs button {
  display: flex;
  align-items: center;
  gap: 6px;
  height: 28px;
  padding: 0 12px;
  border: 1px solid var(--c-border);
  border-radius: 7px;
  background: transparent;
  color: var(--c-t2);
  font-size: 12px;
  font-family: var(--font);
  cursor: pointer;
}
.ap-tabs button.on {
  background: var(--c-primary-soft);
  color: var(--c-primary-text);
  border-color: transparent;
  font-weight: 560;
}
.ap-tab-count {
  min-width: 16px;
  height: 16px;
  padding: 0 4px;
  border-radius: 8px;
  background: var(--c-primary);
  color: #fff;
  font-size: 10px;
  font-weight: 640;
  display: flex;
  align-items: center;
  justify-content: center;
}

.ap-alert {
  margin-bottom: 16px;
  padding: 12px 14px;
  border: 1px solid rgba(229, 72, 77, 0.18);
  border-radius: 10px;
  background: rgba(229, 72, 77, 0.08);
  color: var(--c-danger);
  font-size: 12.5px;
}

.ap-loading { display: flex; flex-direction: column; gap: 12px; }
.ap-skeleton {
  height: 110px;
  border-radius: 12px;
  background: var(--c-bg3);
  animation: pulse 1.5s ease-in-out infinite;
}
@keyframes pulse {
  0%, 100% { opacity: 0.4; }
  50% { opacity: 0.7; }
}

.ap-empty {
  padding: 48px;
  text-align: center;
  color: var(--c-t3);
  font-size: 13.5px;
}

.ap-queue { display: flex; flex-direction: column; gap: 12px; }
.ap-card {
  padding: 16px 18px;
  background: var(--c-bg2);
  border: 1px solid var(--c-border);
  border-radius: 12px;
}
.ap-card-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 8px;
}
.ap-card-who { display: flex; align-items: baseline; gap: 10px; }
.ap-card-user { font-size: 13.5px; font-weight: 620; color: var(--c-t0); }
.ap-card-meta { font-size: 11.5px; color: var(--c-t3); }
.ap-quota-chip {
  font-size: 11px;
  color: var(--c-t2);
  background: var(--c-bg3);
  border: 1px solid var(--c-border);
  padding: 2px 9px;
  border-radius: 12px;
  white-space: nowrap;
}
.ap-card-reason {
  font-size: 12.5px;
  color: var(--c-t1);
  line-height: 1.6;
  margin-bottom: 12px;
  white-space: pre-wrap;
}
.ap-card-actions { display: flex; gap: 8px; }

.ap-btn {
  height: 28px;
  padding: 0 14px;
  border: 1px solid var(--c-border);
  border-radius: 7px;
  background: transparent;
  color: var(--c-t1);
  font-size: 12px;
  font-weight: 540;
  font-family: var(--font);
  cursor: pointer;
}
.ap-btn:disabled { opacity: 0.5; cursor: default; }
.ap-btn-approve {
  background: var(--c-primary);
  border-color: transparent;
  color: #fff;
}
.ap-btn-reject {
  color: var(--c-danger);
  border-color: rgba(229, 72, 77, 0.35);
}

.ap-table { width: 100%; border-collapse: collapse; }
.ap-table th {
  text-align: left;
  font-size: 10.5px;
  font-weight: 600;
  color: var(--c-t3);
  text-transform: uppercase;
  letter-spacing: 0.6px;
  padding: 8px 12px;
  border-bottom: 1px solid var(--c-border);
}
.ap-table td {
  padding: 11px 12px;
  border-bottom: 1px solid var(--c-border);
  font-size: 12.5px;
  color: var(--c-t1);
  vertical-align: top;
}
.ap-note-cell { max-width: 320px; }
.ap-date { white-space: nowrap; color: var(--c-t3); font-size: 12px; }

.ap-badge {
  display: inline-block;
  padding: 2px 9px;
  border-radius: 12px;
  font-size: 11px;
  font-weight: 560;
}
.ap-badge.approved { background: rgba(48, 164, 108, 0.12); color: #2f9e63; }
.ap-badge.rejected { background: rgba(229, 72, 77, 0.1); color: var(--c-danger); }

.ap-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.4);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: var(--z-overlay, 200);
}
.ap-dialog {
  width: 420px;
  max-width: calc(100vw - 48px);
  background: var(--c-bg2);
  border: 1px solid var(--c-border);
  border-radius: 14px;
  padding: 22px 24px;
  box-shadow: var(--c-card-shadow2);
}
.ap-dialog h3 {
  font-size: 15px;
  font-weight: 660;
  color: var(--c-t0);
  margin-bottom: 8px;
}
.ap-dialog p {
  font-size: 12.5px;
  color: var(--c-t2);
  line-height: 1.6;
  margin-bottom: 14px;
}
.ap-field-label {
  display: block;
  font-size: 11.5px;
  font-weight: 560;
  color: var(--c-t2);
  margin: 10px 0 5px;
}
.ap-input {
  width: 100%;
  padding: 8px 10px;
  border: 1px solid var(--c-border);
  border-radius: 8px;
  background: var(--c-input);
  color: var(--c-t0);
  font-size: 12.5px;
  font-family: var(--font);
  outline: none;
  resize: vertical;
}
.ap-input:focus { border-color: var(--c-primary); }
.ap-dialog-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 18px;
}
.ap-action-error {
  margin-top: 10px;
  color: var(--c-danger);
  font-size: 12px;
}

.overlay-enter-active, .overlay-leave-active { transition: opacity 0.15s; }
.overlay-enter-from, .overlay-leave-to { opacity: 0; }
</style>
