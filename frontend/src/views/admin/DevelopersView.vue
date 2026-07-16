<script setup lang="ts">
import { onMounted, ref } from 'vue'
import * as adminApi from '@/api/admin'
import type { AdminDeveloper } from '@/api/admin'

const developers = ref<AdminDeveloper[]>([])
const loading = ref(true)
const error = ref('')
const endpointMissing = ref(false)

// dialog: quota 调整 / suspend / revoke-tokens 三种治理动作
const dialog = ref<{ mode: 'quota' | 'suspend' | 'revoke'; dev: AdminDeveloper } | null>(null)
const quota = ref(10)
const submitting = ref(false)
const actionError = ref('')

async function load() {
  loading.value = true
  error.value = ''
  try {
    const data = await adminApi.listDevelopers()
    developers.value = data.developers
    endpointMissing.value = false
  } catch (e: unknown) {
    const status = (e as { status?: number })?.status
    if (status === 404 || status === 405) {
      endpointMissing.value = true
    } else {
      error.value = (e as { message?: string })?.message || 'Failed to load developers.'
    }
  } finally {
    loading.value = false
  }
}

onMounted(load)

function openQuota(dev: AdminDeveloper) {
  actionError.value = ''
  quota.value = dev.mailboxQuota
  dialog.value = { mode: 'quota', dev }
}

function openSuspend(dev: AdminDeveloper) {
  actionError.value = ''
  dialog.value = { mode: 'suspend', dev }
}

function openRevoke(dev: AdminDeveloper) {
  actionError.value = ''
  dialog.value = { mode: 'revoke', dev }
}

async function resume(dev: AdminDeveloper) {
  actionError.value = ''
  try {
    await adminApi.updateDeveloper(dev.id, { status: 'active' })
    await load()
  } catch (e: unknown) {
    error.value = (e as { message?: string })?.message || 'Failed to resume developer.'
  }
}

async function submit() {
  if (!dialog.value) return
  const { mode, dev } = dialog.value
  submitting.value = true
  actionError.value = ''
  try {
    if (mode === 'quota') {
      await adminApi.updateDeveloper(dev.id, { mailboxQuota: quota.value })
    } else if (mode === 'suspend') {
      await adminApi.updateDeveloper(dev.id, { status: 'suspended' })
    } else {
      await adminApi.revokeDeveloperTokens(dev.id)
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
  <div class="dv">
    <div class="dv-head">
      <h1 class="dv-title">Developers</h1>
      <div v-if="!endpointMissing && !loading" class="dv-count">{{ developers.length }} total</div>
    </div>

    <div v-if="endpointMissing" class="dv-banner">
      Developer governance endpoints (<code>GET/PATCH /admin/developers</code>) land with S17.1.
      Until then, approvals already work in <router-link to="/admin/approvals">Dev Approvals</router-link>.
    </div>

    <div v-else-if="error" class="dv-alert">{{ error }}</div>

    <div v-else-if="loading" class="dv-loading">
      <div v-for="i in 4" :key="i" class="dv-skeleton" />
    </div>

    <div v-else-if="developers.length === 0" class="dv-empty">No developers yet.</div>

    <table v-else class="dv-table">
      <thead>
        <tr><th>Developer</th><th>Status</th><th>Quota</th><th>Tokens</th><th>Approved</th><th>Actions</th></tr>
      </thead>
      <tbody>
        <tr v-for="dev in developers" :key="dev.id" :class="{ suspended: dev.status === 'suspended' }">
          <td>
            <div class="dv-name">{{ dev.username || `User #${dev.userId}` }}</div>
            <div class="dv-email">{{ dev.email }}</div>
          </td>
          <td>
            <span class="dv-badge" :class="dev.status">{{ dev.status }}</span>
          </td>
          <td class="dv-num">{{ dev.quotaUsed ?? '—' }}/{{ dev.mailboxQuota }}</td>
          <td class="dv-num">{{ dev.tokenCount ?? '—' }}</td>
          <td class="dv-date">{{ formatDate(dev.approvedAt) }}</td>
          <td class="dv-actions">
            <button @click="openQuota(dev)">Quota…</button>
            <button v-if="dev.status === 'active'" class="warn" @click="openSuspend(dev)">Suspend…</button>
            <button v-else @click="resume(dev)">Resume</button>
            <button class="warn" @click="openRevoke(dev)">Revoke tokens…</button>
          </td>
        </tr>
      </tbody>
    </table>

    <Teleport to="body">
      <Transition name="overlay">
        <div v-if="dialog" class="dv-overlay" @click.self="dialog = null">
          <div class="dv-dialog">
            <template v-if="dialog.mode === 'quota'">
              <h3>Adjust quota</h3>
              <p>Set mailbox quota for <strong>{{ dialog.dev.username || `User #${dialog.dev.userId}` }}</strong>.
                Currently {{ dialog.dev.quotaUsed ?? '?' }} in use.</p>
              <input v-model.number="quota" type="number" min="1" max="1000" class="dv-input" />
            </template>
            <template v-else-if="dialog.mode === 'suspend'">
              <h3>Suspend developer</h3>
              <p>
                Suspend <strong>{{ dialog.dev.username || `User #${dialog.dev.userId}` }}</strong>?
                All their API tokens stop working immediately and managed mailboxes stop sending/receiving.
              </p>
            </template>
            <template v-else>
              <h3>Revoke all tokens</h3>
              <p>
                Revoke every API token of <strong>{{ dialog.dev.username || `User #${dialog.dev.userId}` }}</strong>?
                Running integrations will get <code>401</code> until new tokens are created.
              </p>
            </template>
            <div class="dv-dialog-actions">
              <button class="dv-btn" :disabled="submitting" @click="dialog = null">Cancel</button>
              <button
                class="dv-btn"
                :class="dialog.mode === 'quota' ? 'primary' : 'danger'"
                :disabled="submitting || (dialog.mode === 'quota' && (!quota || quota < 1))"
                @click="submit"
              >{{ submitting ? 'Working…' : dialog.mode === 'quota' ? 'Save quota' : dialog.mode === 'suspend' ? 'Suspend' : 'Revoke all' }}</button>
            </div>
            <p v-if="actionError" class="dv-action-error">{{ actionError }}</p>
          </div>
        </div>
      </Transition>
    </Teleport>
  </div>
</template>

<style scoped>
.dv {
  max-width: 960px;
  margin: 0 auto;
  padding: 36px 40px;
  position: relative;
  z-index: 1;
}
.dv-head {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 20px;
}
.dv-title {
  font-size: 22px;
  font-weight: 680;
  color: var(--c-t0);
  letter-spacing: -0.4px;
}
.dv-count {
  font-size: 12px;
  color: var(--c-t3);
  background: var(--c-bg3);
  padding: 3px 10px;
  border-radius: 20px;
  border: 1px solid var(--c-border);
}

.dv-banner {
  padding: 14px 16px;
  border: 1px solid rgba(217, 168, 61, 0.35);
  border-radius: 10px;
  background: rgba(217, 168, 61, 0.08);
  color: var(--c-t1);
  font-size: 12.5px;
  line-height: 1.7;
}
.dv-banner code {
  font-family: var(--mono);
  font-size: 11.5px;
  background: var(--c-bg3);
  padding: 1px 5px;
  border-radius: 4px;
}
.dv-banner a { color: var(--c-primary-text, var(--c-primary)); }

.dv-alert {
  padding: 12px 14px;
  border: 1px solid rgba(229, 72, 77, 0.18);
  border-radius: 10px;
  background: rgba(229, 72, 77, 0.08);
  color: var(--c-danger);
  font-size: 12.5px;
}

.dv-loading { display: flex; flex-direction: column; gap: 10px; }
.dv-skeleton {
  height: 52px;
  border-radius: 10px;
  background: var(--c-bg3);
  animation: pulse 1.5s ease-in-out infinite;
}
@keyframes pulse {
  0%, 100% { opacity: 0.4; }
  50% { opacity: 0.7; }
}

.dv-empty {
  padding: 48px;
  text-align: center;
  color: var(--c-t3);
  font-size: 13.5px;
}

.dv-table { width: 100%; border-collapse: collapse; }
.dv-table th {
  text-align: left;
  font-size: 10.5px;
  font-weight: 600;
  color: var(--c-t3);
  text-transform: uppercase;
  letter-spacing: 0.6px;
  padding: 8px 12px;
  border-bottom: 1px solid var(--c-border);
}
.dv-table td {
  padding: 11px 12px;
  border-bottom: 1px solid var(--c-border);
  font-size: 12.5px;
  color: var(--c-t1);
}
.dv-table tr:hover td { background: var(--c-hover); }
.dv-table tr.suspended td { opacity: 0.55; }

.dv-name { font-weight: 560; color: var(--c-t0); }
.dv-email { font-size: 11.5px; color: var(--c-t3); }
.dv-num { font-variant-numeric: tabular-nums; }
.dv-date { white-space: nowrap; color: var(--c-t3); font-size: 12px; }

.dv-badge {
  display: inline-block;
  padding: 2px 9px;
  border-radius: 12px;
  font-size: 11px;
  font-weight: 560;
}
.dv-badge.active { background: rgba(48, 164, 108, 0.12); color: #2f9e63; }
.dv-badge.suspended { background: rgba(229, 72, 77, 0.1); color: var(--c-danger); }

.dv-actions { display: flex; gap: 6px; flex-wrap: wrap; }
.dv-actions button {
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
.dv-actions button:hover { color: var(--c-t0); background: var(--c-hover); }
.dv-actions button.warn { color: var(--c-danger); border-color: rgba(229, 72, 77, 0.3); }

.dv-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.4);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: var(--z-overlay, 200);
}
.dv-dialog {
  width: 400px;
  max-width: calc(100vw - 48px);
  background: var(--c-bg2);
  border: 1px solid var(--c-border);
  border-radius: 14px;
  padding: 22px 24px;
  box-shadow: var(--c-card-shadow2);
}
.dv-dialog h3 { font-size: 15px; font-weight: 660; color: var(--c-t0); margin-bottom: 8px; }
.dv-dialog p { font-size: 12.5px; color: var(--c-t2); line-height: 1.6; margin-bottom: 12px; }
.dv-dialog code { font-family: var(--mono); font-size: 11.5px; }
.dv-input {
  width: 100%;
  padding: 8px 10px;
  border: 1px solid var(--c-border);
  border-radius: 8px;
  background: var(--c-input);
  color: var(--c-t0);
  font-size: 12.5px;
  font-family: var(--font);
  outline: none;
}
.dv-input:focus { border-color: var(--c-primary); }
.dv-dialog-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 18px;
}
.dv-btn {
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
.dv-btn:disabled { opacity: 0.5; cursor: default; }
.dv-btn.primary { background: var(--c-primary); border-color: transparent; color: #fff; }
.dv-btn.danger { background: var(--c-danger); border-color: transparent; color: #fff; }
.dv-action-error { margin-top: 10px; color: var(--c-danger); font-size: 12px; }

.overlay-enter-active, .overlay-leave-active { transition: opacity 0.15s; }
.overlay-enter-from, .overlay-leave-to { opacity: 0; }
</style>
