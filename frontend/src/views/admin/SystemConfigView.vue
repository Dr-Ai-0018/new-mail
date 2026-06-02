<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useAdminStore } from '@/stores/admin'

const admin = useAdminStore()
const saving = ref(false)
const saved = ref(false)

// Local form state
const registrationEnabled = ref(true)
const rateLimitMultiplier = ref(1.0)

function extractConfigValue<T>(key: string, fallback: T): T {
  const entry = admin.configData?.config?.[key]
  return entry ? (entry.value as T) : fallback
}

onMounted(async () => {
  await admin.fetchConfig()
  if (admin.configData) {
    registrationEnabled.value = extractConfigValue('registration_enabled', true)
    rateLimitMultiplier.value = extractConfigValue('rate_limit_multiplier', 1.0)
  }
})

async function handleSave() {
  saving.value = true
  saved.value = false
  try {
    await admin.saveConfig({
      registrationEnabled: registrationEnabled.value,
      rateLimitMultiplier: rateLimitMultiplier.value,
    })
    saved.value = true
    setTimeout(() => { saved.value = false }, 3000)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="cfg">
    <h1 class="cfg-title">System Configuration</h1>

    <div v-if="admin.configLoading" class="cfg-loading">Loading...</div>

    <div v-else class="cfg-form">
      <div v-if="admin.configError" class="cfg-alert">
        {{ admin.configError }}
      </div>

      <div class="cfg-section">
        <h3>Registration</h3>
        <label class="cfg-toggle">
          <input type="checkbox" v-model="registrationEnabled" />
          <span>Allow new user registration</span>
        </label>
      </div>

      <div class="cfg-section">
        <h3>Quotas</h3>
        <p class="cfg-note">
          Default mailbox quotas are hidden for now until backend quota provisioning is wired to Stalwart.
        </p>
      </div>

      <div class="cfg-section">
        <h3>Rate Limiting</h3>
        <label class="cfg-field">
          <span class="cfg-label">Rate limit multiplier</span>
          <input type="number" v-model.number="rateLimitMultiplier" min="0.1" step="0.1" class="cfg-input" />
          <span class="cfg-hint">1.0 = default limits. 2.0 = double all limits.</span>
        </label>
      </div>

      <div class="cfg-footer">
        <button class="cfg-save" :disabled="saving" @click="handleSave">
          {{ saving ? 'Saving...' : 'Save Changes' }}
        </button>
        <span v-if="saved" class="cfg-saved">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"><polyline points="20 6 9 17 4 12"/></svg>
          Saved
        </span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.cfg {
  max-width: 600px;
  margin: 0 auto;
  padding: 36px 40px;
  position: relative;
  z-index: 1;
}
.cfg-title {
  font-size: 22px;
  font-weight: 680;
  color: var(--c-t0);
  margin-bottom: 28px;
}
.cfg-loading {
  color: var(--c-t3);
  font-size: 13px;
}
.cfg-section {
  margin-bottom: 28px;
}
.cfg-section h3 {
  font-size: 13px;
  font-weight: 600;
  color: var(--c-t1);
  margin-bottom: 12px;
}
.cfg-toggle {
  display: flex;
  align-items: center;
  gap: 10px;
  cursor: pointer;
  font-size: 13px;
  color: var(--c-t1);
}
.cfg-toggle input {
  width: 16px;
  height: 16px;
  accent-color: var(--c-primary);
}
.cfg-alert {
  margin-bottom: 18px;
  padding: 12px 14px;
  border: 1px solid rgba(229, 72, 77, 0.18);
  border-radius: 10px;
  background: rgba(229, 72, 77, 0.08);
  color: var(--c-danger);
  font-size: 12.5px;
}
.cfg-field {
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.cfg-note {
  font-size: 12.5px;
  line-height: 1.5;
  color: var(--c-t3);
}
.cfg-label {
  font-size: 12.5px;
  color: var(--c-t2);
}
.cfg-input {
  width: 160px;
  height: 34px;
  padding: 0 10px;
  border: 1px solid var(--c-border);
  border-radius: 7px;
  background: var(--c-input);
  color: var(--c-t0);
  font-size: 13px;
  font-family: var(--font);
  outline: none;
  transition: border-color 0.15s;
}
.cfg-input:focus {
  border-color: var(--c-primary);
}
.cfg-hint {
  font-size: 11px;
  color: var(--c-t3);
}
.cfg-footer {
  display: flex;
  align-items: center;
  gap: 12px;
  padding-top: 12px;
  border-top: 1px solid var(--c-border);
}
.cfg-save {
  height: 34px;
  padding: 0 20px;
  border: none;
  border-radius: 8px;
  background: var(--c-gradient2);
  color: #fff;
  font-size: 13px;
  font-weight: 540;
  font-family: var(--font);
  cursor: pointer;
  transition: filter 0.12s, transform 0.1s;
}
.cfg-save:hover { filter: brightness(1.1); }
.cfg-save:disabled { opacity: 0.6; cursor: default; }
.cfg-saved {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  color: var(--c-success);
}
.cfg-saved svg {
  width: 14px;
  height: 14px;
}
</style>
