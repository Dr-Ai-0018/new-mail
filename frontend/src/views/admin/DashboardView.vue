<script setup lang="ts">
import { onMounted } from 'vue'
import { useAdminStore } from '@/stores/admin'

const admin = useAdminStore()

onMounted(() => {
  admin.fetchDashboard()
})
</script>

<template>
  <div class="dash">
    <h1 class="dash-title">Dashboard</h1>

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
