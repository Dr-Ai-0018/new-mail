<script setup lang="ts">
import { onMounted, ref } from 'vue'
import * as devApi from '@/api/developer'

const tokenCount = ref<number | null>(null)
const activeTokens = ref(0)
const quotaUsed = ref<number | null>(null)
const quotaLimit = ref<number | null>(null)
const stats = ref<devApi.DevStatsOverview | null>(null)

onMounted(async () => {
  try {
    stats.value = await devApi.getDevStats()
  } catch {
    stats.value = null
  }
  try {
    const tokens = await devApi.listTokens()
    tokenCount.value = tokens.length
    activeTokens.value = tokens.filter(
      (t) => !t.revokedAt && (!t.expiresAt || new Date(t.expiresAt) > new Date()),
    ).length
  } catch {
    tokenCount.value = null
  }
  try {
    const result = await devApi.listDevMailboxes()
    quotaUsed.value = result.quotaUsed
    quotaLimit.value = result.quotaLimit
  } catch {
    quotaUsed.value = null
  }
})
</script>

<template>
  <div class="dev-page">
    <header class="dev-head">
      <div>
        <h2>Overview</h2>
        <p>Your developer account at a glance.</p>
      </div>
    </header>

    <div class="stat-grid">
      <div class="stat-card">
        <div class="k">Mailbox quota</div>
        <div class="v">{{ quotaUsed !== null ? `${quotaUsed}/${quotaLimit}` : '—' }}</div>
        <div class="sub">managed mailboxes</div>
      </div>
      <div class="stat-card">
        <div class="k">Active tokens</div>
        <div class="v">{{ tokenCount !== null ? activeTokens : '—' }}</div>
        <div class="sub">of {{ tokenCount ?? '—' }} total</div>
      </div>
      <div class="stat-card">
        <div class="k">API calls · 7d</div>
        <div class="v">{{ stats ? stats.apiCalls : '—' }}</div>
        <div class="sub">{{ stats ? `${stats.sent} sent · ${(stats.errorRate * 100).toFixed(1)}% errors` : 'stats unavailable' }}</div>
      </div>
      <div class="stat-card">
        <div class="k">Send limit</div>
        <div class="v">30<span style="font-size: 12px">/h</span></div>
        <div class="sub">hard limit, fail-closed</div>
      </div>
    </div>

    <section class="dev-card">
      <p class="quickstart-title">Quick start</p>
      <ol class="quickstart">
        <li>Create an API token in <router-link to="/dev/tokens">Tokens</router-link> — copy the plaintext once.</li>
        <li>Create a managed mailbox (Mailboxes page, or via API).</li>
        <li>Call the API — full reference and copy-paste examples in <router-link to="/dev/docs">Docs</router-link>.</li>
      </ol>
    </section>
  </div>
</template>

<style scoped>
.quickstart-title {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--c-t1);
  margin-bottom: 8px;
}
.quickstart {
  padding-left: 18px;
  font-size: 12.5px;
  color: var(--c-t2);
  line-height: 1.9;
}
.quickstart a { color: var(--c-primary-text, var(--c-primary)); }
</style>
