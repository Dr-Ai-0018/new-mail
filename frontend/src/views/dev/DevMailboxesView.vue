<script setup lang="ts">
import { onMounted, ref } from 'vue'
import * as devApi from '@/api/developer'
import type { ManagedMailbox } from '@/api/developer'
import { useToast } from '@/composables/useToast'

const toast = useToast()

const mailboxes = ref<ManagedMailbox[]>([])
const quotaUsed = ref(0)
const quotaLimit = ref(0)
const loading = ref(true)
/** 控制台会话端点尚未接线(S17):404/405 时置位 */
const endpointMissing = ref(false)

const createOpen = ref(false)
const localpart = ref('')
const label = ref('')
const creating = ref(false)
const formError = ref('')

async function load() {
  loading.value = true
  try {
    const result = await devApi.listDevMailboxes()
    mailboxes.value = result.mailboxes
    quotaUsed.value = result.quotaUsed
    quotaLimit.value = result.quotaLimit
    endpointMissing.value = false
  } catch (e: unknown) {
    const status = (e as { status?: number }).status
    if (status === 404 || status === 405) {
      endpointMissing.value = true
    }
    mailboxes.value = []
  } finally {
    loading.value = false
  }
}

onMounted(load)

async function create() {
  formError.value = ''
  const lp = localpart.value.trim().toLowerCase()
  if (!lp) {
    formError.value = 'Localpart is required'
    return
  }
  creating.value = true
  try {
    await devApi.createDevMailbox({ localpart: lp, label: label.value.trim() })
    toast.success(`Mailbox ${lp}@ created`)
    createOpen.value = false
    localpart.value = ''
    label.value = ''
    await load()
  } catch (e: unknown) {
    formError.value = (e as { message?: string }).message ?? 'Failed to create mailbox'
  } finally {
    creating.value = false
  }
}

async function remove(mb: ManagedMailbox) {
  if (!window.confirm(`Delete ${mb.address}? All its mail is destroyed. This cannot be undone.`)) return
  try {
    await devApi.deleteDevMailbox(mb.id)
    toast.success('Mailbox deleted')
    await load()
  } catch {
    toast.error('Failed to delete mailbox')
  }
}
</script>

<template>
  <div class="dev-page">
    <header class="dev-head">
      <div>
        <h2>Managed Mailboxes</h2>
        <p>
          Real, isolated mailboxes owned by your developer account.
          <template v-if="quotaLimit">Quota: <code>{{ quotaUsed }}/{{ quotaLimit }}</code></template>
        </p>
      </div>
      <button class="dev-btn primary" :disabled="endpointMissing" @click="createOpen = !createOpen">
        {{ createOpen ? 'Cancel' : '+ New mailbox' }}
      </button>
    </header>

    <div v-if="endpointMissing" class="dev-banner">
      Console endpoints for mailboxes are landing in S17. Until then, manage mailboxes with your
      API token via <code>/api/dev/v1/mailboxes</code> — see the Docs page for examples.
    </div>

    <section v-if="createOpen" class="dev-card">
      <label class="f-label">Address</label>
      <div class="addr-row">
        <input v-model="localpart" class="f-input" placeholder="order-bot" maxlength="64" />
        <span class="addr-domain">@…</span>
      </div>
      <label class="f-label">Label (optional)</label>
      <input v-model="label" class="f-input" placeholder="e.g. Order notifications bot" maxlength="128" />
      <div v-if="formError" class="f-error">{{ formError }}</div>
      <button class="dev-btn primary" style="margin-top: 12px" :disabled="creating" @click="create">
        {{ creating ? 'Creating…' : 'Create mailbox' }}
      </button>
    </section>

    <div v-if="loading" class="dev-empty">Loading…</div>
    <div v-else-if="!endpointMissing && mailboxes.length === 0" class="dev-empty">
      No mailboxes yet. Create one to start sending and receiving via the API.
    </div>
    <table v-else-if="mailboxes.length" class="dev-table">
      <thead>
        <tr><th>Address</th><th>Label</th><th>Status</th><th>Created</th><th></th></tr>
      </thead>
      <tbody>
        <tr v-for="mb in mailboxes" :key="mb.id" :class="{ dead: mb.status !== 'active' }">
          <td><code>{{ mb.address }}</code></td>
          <td>{{ mb.label || '—' }}</td>
          <td><span class="state" :class="mb.status">{{ mb.status }}</span></td>
          <td>{{ new Date(mb.createdAt).toLocaleDateString() }}</td>
          <td><button class="dev-btn danger sm" @click="remove(mb)">Delete</button></td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.addr-row {
  display: flex;
  align-items: center;
  gap: 6px;
}
.addr-domain {
  font-family: var(--mono);
  font-size: 12.5px;
  color: var(--c-t3);
}
</style>
