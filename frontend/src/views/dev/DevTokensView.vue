<script setup lang="ts">
import { onMounted, ref } from 'vue'
import * as devApi from '@/api/developer'
import type { ApiTokenInfo } from '@/api/developer'
import { useToast } from '@/composables/useToast'

const toast = useToast()

const tokens = ref<ApiTokenInfo[]>([])
const loading = ref(true)

// 创建表单
const createOpen = ref(false)
const name = ref('')
const scopes = ref<Set<string>>(new Set(['mailboxes:read', 'messages:read']))
const expiresInDays = ref<number | null>(null)
const creating = ref(false)
const formError = ref('')

// 一次性明文展示
const createdToken = ref('')
const copied = ref(false)

async function load() {
  loading.value = true
  try {
    tokens.value = await devApi.listTokens()
  } catch {
    tokens.value = []
  } finally {
    loading.value = false
  }
}

onMounted(load)

function toggleScope(key: string) {
  const s = scopes.value
  if (s.has(key)) s.delete(key)
  else s.add(key)
  scopes.value = new Set(s)
}

async function create() {
  formError.value = ''
  if (!name.value.trim()) {
    formError.value = 'Token name is required'
    return
  }
  if (scopes.value.size === 0) {
    formError.value = 'Select at least one scope'
    return
  }
  creating.value = true
  try {
    const result = await devApi.createToken({
      name: name.value.trim(),
      scopes: [...scopes.value],
      expiresInDays: expiresInDays.value,
    })
    createdToken.value = result.token
    copied.value = false
    createOpen.value = false
    name.value = ''
    await load()
  } catch (e: unknown) {
    formError.value = (e as { message?: string }).message ?? 'Failed to create token'
  } finally {
    creating.value = false
  }
}

async function copyToken() {
  try {
    await navigator.clipboard.writeText(createdToken.value)
    copied.value = true
  } catch {
    toast.error('Copy failed — select and copy manually')
  }
}

function dismissCreated() {
  createdToken.value = ''
  copied.value = false
}

async function revoke(token: ApiTokenInfo) {
  if (!window.confirm(`Revoke "${token.name}" (${token.prefix}…)? Requests using it will fail immediately.`)) return
  try {
    await devApi.revokeToken(token.id)
    toast.success('Token revoked')
    await load()
  } catch {
    toast.error('Failed to revoke token')
  }
}

function fmtDate(iso: string | null): string {
  if (!iso) return '—'
  return new Date(iso).toLocaleString()
}

function tokenState(t: ApiTokenInfo): string {
  if (t.revokedAt) return 'revoked'
  if (t.expiresAt && new Date(t.expiresAt) < new Date()) return 'expired'
  return 'active'
}
</script>

<template>
  <div class="dev-page">
    <header class="dev-head">
      <div>
        <h2>API Tokens</h2>
        <p>Bearer tokens for <code>/api/dev/v1</code>. The plaintext is shown only once at creation.</p>
      </div>
      <button class="dev-btn primary" @click="createOpen = !createOpen">
        {{ createOpen ? 'Cancel' : '+ New token' }}
      </button>
    </header>

    <!-- 一次性明文 -->
    <div v-if="createdToken" class="token-reveal">
      <div class="reveal-head">
        <strong>Token created — copy it now.</strong>
        <span>It will never be shown again.</span>
      </div>
      <div class="reveal-row">
        <code class="reveal-code">{{ createdToken }}</code>
        <button class="dev-btn" @click="copyToken">{{ copied ? '✓ Copied' : 'Copy' }}</button>
        <button class="dev-btn ghost" @click="dismissCreated">Done</button>
      </div>
    </div>

    <!-- 创建表单 -->
    <section v-if="createOpen" class="dev-card">
      <label class="f-label">Name</label>
      <input v-model="name" class="f-input" placeholder="e.g. production / ci-tests" maxlength="128" />

      <label class="f-label">Scopes</label>
      <div class="scope-list">
        <label v-for="s in devApi.DEV_SCOPES" :key="s.key" class="scope-row">
          <input type="checkbox" :checked="scopes.has(s.key)" @change="toggleScope(s.key)" />
          <code>{{ s.key }}</code>
          <span>{{ s.desc }}</span>
        </label>
      </div>

      <label class="f-label">Expiry</label>
      <select v-model="expiresInDays" class="f-input f-select">
        <option :value="null">Never</option>
        <option :value="30">30 days</option>
        <option :value="90">90 days</option>
        <option :value="365">1 year</option>
      </select>

      <div v-if="formError" class="f-error">{{ formError }}</div>
      <button class="dev-btn primary" :disabled="creating" @click="create">
        {{ creating ? 'Creating…' : 'Create token' }}
      </button>
    </section>

    <!-- 列表 -->
    <div v-if="loading" class="dev-empty">Loading…</div>
    <div v-else-if="tokens.length === 0" class="dev-empty">No tokens yet. Create one to call the API.</div>
    <table v-else class="dev-table">
      <thead>
        <tr>
          <th>Name</th><th>Prefix</th><th>Scopes</th><th>Last used</th><th>Expires</th><th>Status</th><th></th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="t in tokens" :key="t.id" :class="{ dead: tokenState(t) !== 'active' }">
          <td>{{ t.name }}</td>
          <td><code>{{ t.prefix }}…</code></td>
          <td class="scopes-cell">{{ t.scopes.join(', ') || '—' }}</td>
          <td>{{ fmtDate(t.lastUsedAt) }}</td>
          <td>{{ fmtDate(t.expiresAt) }}</td>
          <td>
            <span class="state" :class="tokenState(t)">{{ tokenState(t) }}</span>
          </td>
          <td>
            <button v-if="tokenState(t) === 'active'" class="dev-btn danger sm" @click="revoke(t)">Revoke</button>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.token-reveal {
  margin-bottom: 18px;
  padding: 14px 16px;
  border: 1px solid rgba(46, 158, 91, 0.35);
  background: rgba(46, 158, 91, 0.06);
  border-radius: 10px;
}
.reveal-head {
  font-size: 12.5px;
  color: var(--c-t1);
  display: flex;
  gap: 8px;
  align-items: baseline;
}
.reveal-head span { color: var(--c-danger, #e5484d); font-size: 11.5px; }
.reveal-row {
  margin-top: 10px;
  display: flex;
  gap: 8px;
  align-items: center;
}
.reveal-code {
  flex: 1;
  padding: 8px 12px;
  background: var(--c-bg3);
  border: 1px solid var(--c-border);
  border-radius: 7px;
  font-family: var(--mono);
  font-size: 12px;
  color: var(--c-t0);
  overflow-x: auto;
  white-space: nowrap;
  user-select: all;
}

.scope-list {
  display: flex;
  flex-direction: column;
  gap: 7px;
  margin-bottom: 4px;
}
.scope-row {
  display: flex;
  gap: 8px;
  align-items: center;
  font-size: 12px;
  color: var(--c-t2);
  cursor: pointer;
}
.scope-row code {
  font-family: var(--mono);
  font-size: 11.5px;
  color: var(--c-t0);
  background: var(--c-bg3);
  padding: 2px 6px;
  border-radius: 4px;
  min-width: 130px;
}
.f-select { width: 160px; }
</style>
