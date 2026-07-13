<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAdminStore } from '@/stores/admin'
import * as adminApi from '@/api/admin'
import type { AdminHealth, AdminStatsOverview } from '@/api/admin'

const admin = useAdminStore()
const router = useRouter()
const health = ref<AdminHealth | null>(null)
const devStats = ref<AdminStatsOverview | null>(null)

onMounted(async () => {
  admin.fetchDashboard()
  admin.fetchDevPendingCount()
  try {
    devStats.value = await adminApi.getAdminStats()
  } catch {
    devStats.value = null
  }
  // 健康检查会真实探测 Stalwart,放最后且失败静默
  try {
    health.value = await adminApi.getAdminHealth()
  } catch {
    health.value = null
  }
})
</script>

<template>
  <div class="dash">
    <h1 class="dash-title">Overview</h1>

    <div v-if="health" class="dash-health">
      <span
        v-for="(svc, name) in health.services"
        :key="name"
        class="dash-health-item"
        :class="svc.status"
        :title="svc.detail ?? ''"
      >
        <span class="dash-health-dot" />{{ name }}
      </span>
    </div>

    <div
      v-if="(admin.devPendingCount ?? 0) > 0"
      class="dash-pending"
      role="button"
      @click="router.push('/admin/approvals')"
    >
      <span class="dash-pending-count">{{ admin.devPendingCount }}</span>
      developer application{{ admin.devPendingCount === 1 ? '' : 's' }} waiting for review →
    </div>

    <div v-if="admin.loadingDashboard" class="dash-loading">
      <div v-for="i in 4" :key="i" class="dash-card-skeleton" />
    </div>

    <div v-else-if="admin.dashboardError" class="dash-error">
      <p>{{ admin.dashboardError }}</p>
    </div>

    <div v-else-if="admin.dashboard" class="dash-grid">
      <div class="dash-card">
        <div class="dash-card-label">Total Users</div>
        <div class="dash-card-value">{{ admin.dashboard.totalUsers }}</div>
      </div>
      <div class="dash-card">
        <div class="dash-card-label">Active Users</div>
        <div class="dash-card-value">{{ admin.dashboard.activeUsers }}</div>
      </div>
      <div class="dash-card">
        <div class="dash-card-label">Registered Today</div>
        <div class="dash-card-value">{{ admin.dashboard.todayRegistered }}</div>
      </div>
      <div class="dash-card">
        <div class="dash-card-label">Emails Sent</div>
        <div class="dash-card-value">{{ admin.dashboard.totalEmailsSent }}</div>
      </div>
      <div v-if="admin.dashboard.dbSizeMb != null" class="dash-card">
        <div class="dash-card-label">Database Size</div>
        <div class="dash-card-value">{{ admin.dashboard.dbSizeMb }} MB</div>
      </div>
      <template v-if="devStats">
        <div class="dash-card">
          <div class="dash-card-label">Developers</div>
          <div class="dash-card-value">{{ devStats.activeDevelopers }}<span class="dash-card-dim">/{{ devStats.totalDevelopers }}</span></div>
        </div>
        <div class="dash-card">
          <div class="dash-card-label">Managed Mailboxes</div>
          <div class="dash-card-value">{{ devStats.managedMailboxes }}</div>
        </div>
        <div class="dash-card">
          <div class="dash-card-label">API Calls · 7d</div>
          <div class="dash-card-value">{{ devStats.apiCalls }}</div>
        </div>
        <div class="dash-card">
          <div class="dash-card-label">API Sent · 7d</div>
          <div class="dash-card-value">{{ devStats.sent }}</div>
        </div>
      </template>
    </div>

    <div v-else class="dash-error">
      <p>No dashboard data available</p>
    </div>
  </div>
</template>

<style scoped>
.dash {
  max-width: 900px;
  margin: 0 auto;
  padding: 36px 40px;
  position: relative;
  z-index: 1;
}
.dash-title {
  font-size: 22px;
  font-weight: 680;
  color: var(--c-t0);
  letter-spacing: -0.4px;
  margin-bottom: 28px;
}

.dash-health {
  display: flex;
  gap: 14px;
  margin-bottom: 16px;
}
.dash-health-item {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--c-t2);
  text-transform: capitalize;
}
.dash-health-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--c-t4);
}
.dash-health-item.healthy .dash-health-dot { background: #2f9e63; }
.dash-health-item.down .dash-health-dot { background: var(--c-danger); }

.dash-card-dim {
  font-size: 16px;
  font-weight: 500;
  color: var(--c-t3);
}

.dash-pending {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 16px;
  margin-bottom: 18px;
  border: 1px solid var(--c-primary-soft);
  border-radius: 10px;
  background: var(--c-primary-soft);
  color: var(--c-primary-text);
  font-size: 13px;
  font-weight: 540;
  cursor: pointer;
  transition: transform 0.15s;
}
.dash-pending:hover { transform: translateY(-1px); }
.dash-pending-count {
  min-width: 22px;
  height: 22px;
  padding: 0 6px;
  border-radius: 11px;
  background: var(--c-primary);
  color: #fff;
  font-size: 12px;
  font-weight: 660;
  display: flex;
  align-items: center;
  justify-content: center;
}

.dash-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: 14px;
}

.dash-card {
  padding: 20px 22px;
  background: var(--c-bg2);
  border: 1px solid var(--c-border);
  border-radius: 12px;
  transition: border-color 0.15s, box-shadow 0.15s, transform 0.15s;
}
.dash-card:hover {
  border-color: var(--c-border2);
  box-shadow: var(--c-card-shadow2);
  transform: translateY(-2px);
}
.dash-card-label {
  font-size: 11.5px;
  font-weight: 500;
  color: var(--c-t3);
  text-transform: uppercase;
  letter-spacing: 0.5px;
  margin-bottom: 8px;
}
.dash-card-value {
  font-size: 28px;
  font-weight: 700;
  color: var(--c-t0);
  font-variant-numeric: tabular-nums;
}

.dash-loading {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: 14px;
}
.dash-card-skeleton {
  height: 90px;
  border-radius: 12px;
  background: var(--c-bg3);
  animation: pulse 1.5s ease-in-out infinite;
}
@keyframes pulse {
  0%, 100% { opacity: 0.4; }
  50% { opacity: 0.7; }
}

.dash-error {
  padding: 40px;
  text-align: center;
  color: var(--c-t3);
  font-size: 14px;
}
</style>
