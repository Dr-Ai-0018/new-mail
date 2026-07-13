<script setup lang="ts">
import { onMounted, ref } from 'vue'
import * as devApi from '@/api/developer'
import type { DevApiLog } from '@/api/developer'

const logs = ref<DevApiLog[]>([])
const loading = ref(true)
const error = ref('')

async function load() {
  loading.value = true
  error.value = ''
  try {
    const data = await devApi.getDevLogs(100)
    logs.value = data.logs
  } catch (e: unknown) {
    error.value = (e as { message?: string })?.message || 'Failed to load request logs.'
  } finally {
    loading.value = false
  }
}

onMounted(load)

function formatTime(iso: string): string {
  return new Date(iso).toLocaleString([], {
    month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit',
  })
}

function statusClass(status: number): string {
  if (status >= 500) return 'err'
  if (status >= 400) return 'warn'
  return 'ok'
}
</script>

<template>
  <div class="dev-page">
    <header class="dev-head">
      <div>
        <h2>Request Logs</h2>
        <p>Your last 100 API requests · retained 7 days.</p>
      </div>
      <button class="dev-btn" @click="load">Refresh</button>
    </header>

    <div v-if="error" class="dev-banner">{{ error }}</div>

    <div v-else-if="loading" class="logs-loading">Loading…</div>

    <div v-else-if="logs.length === 0" class="logs-empty">
      No requests yet — call the API with a token and they show up here.
    </div>

    <table v-else class="dev-table">
      <thead>
        <tr><th>Time</th><th>Method</th><th>Path</th><th>Status</th><th>Latency</th><th>Token</th></tr>
      </thead>
      <tbody>
        <tr v-for="(log, i) in logs" :key="i">
          <td class="log-time">{{ formatTime(log.timestamp) }}</td>
          <td><code>{{ log.method }}</code></td>
          <td class="log-path"><code>{{ log.path }}</code></td>
          <td><span class="log-status" :class="statusClass(log.status)">{{ log.status }}</span></td>
          <td class="log-num">{{ log.latencyMs }} ms</td>
          <td><code>{{ log.tokenPrefix }}…</code></td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.logs-loading,
.logs-empty {
  padding: 40px;
  text-align: center;
  color: var(--c-t3);
  font-size: 12.5px;
}
.log-time { white-space: nowrap; color: var(--c-t3); font-size: 11.5px; }
.log-path { max-width: 340px; overflow: hidden; text-overflow: ellipsis; }
.log-num { font-variant-numeric: tabular-nums; white-space: nowrap; }
.log-status {
  display: inline-block;
  padding: 1px 8px;
  border-radius: 10px;
  font-size: 11px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.log-status.ok { background: rgba(48, 164, 108, 0.12); color: #2f9e63; }
.log-status.warn { background: rgba(217, 168, 61, 0.15); color: #b8860b; }
.log-status.err { background: rgba(229, 72, 77, 0.1); color: var(--c-danger); }
</style>
