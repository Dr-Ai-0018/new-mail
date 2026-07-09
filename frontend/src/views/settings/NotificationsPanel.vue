<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useSettings } from '@/composables/useSettings'
import { useToast } from '@/composables/useToast'
import KCheckbox from '@/components/ui/KCheckbox.vue'

const { t } = useI18n()
const { settings, ensureLoaded, save: saveSettings } = useSettings()
const toast = useToast()
const saving = ref(false)
const quietHoursEnabled = ref(false)

onMounted(async () => {
  const loaded = await ensureLoaded()
  quietHoursEnabled.value = !!(loaded?.quietHoursStart && loaded?.quietHoursEnd)
})

function setQuietHoursEnabled(enabled: boolean) {
  quietHoursEnabled.value = enabled
  if (!settings.value) return
  if (enabled) {
    settings.value.quietHoursStart = settings.value.quietHoursStart || '22:00'
    settings.value.quietHoursEnd = settings.value.quietHoursEnd || '08:00'
  } else {
    settings.value.quietHoursStart = null
    settings.value.quietHoursEnd = null
  }
}

function normalizeTime(value: string | null | undefined): string | null {
  const trimmed = value?.trim()
  return trimmed ? trimmed : null
}

async function save() {
  if (!settings.value) return
  let quietHoursStart = normalizeTime(settings.value.quietHoursStart)
  let quietHoursEnd = normalizeTime(settings.value.quietHoursEnd)
  if (quietHoursEnabled.value) {
    if (!quietHoursStart || !quietHoursEnd) {
      toast.error(t('settings.notifications.quietHoursInvalid'))
      return
    }
  } else {
    quietHoursStart = null
    quietHoursEnd = null
  }
  saving.value = true
  try {
    await saveSettings({
      desktopNotifyEnabled: settings.value.desktopNotifyEnabled,
      notifySoundEnabled: settings.value.notifySoundEnabled,
      quietHoursStart,
      quietHoursEnd,
    })
    settings.value.quietHoursStart = quietHoursStart
    settings.value.quietHoursEnd = quietHoursEnd
    toast.success(t('settings.notifications.saved'))
  } catch (e: unknown) {
    toast.error((e as { message?: string })?.message || t('toast.saveFailed'))
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="s-panel">
    <header class="s-panel-head">
      <h1 class="s-panel-title">{{ t('settings.notifications.title') }}</h1>
      <p class="s-panel-desc">{{ t('settings.notifications.description') }}</p>
    </header>

    <template v-if="settings">
      <section class="s-card">
        <div class="s-card-head">
          <h2 class="s-card-title">{{ t('settings.notifications.alerts') }}</h2>
        </div>
        <div class="s-check-stack">
          <KCheckbox
            v-model="settings.desktopNotifyEnabled"
            :label="t('settings.notifications.desktop')"
            :description="t('settings.notifications.desktopDesc')"
          />
          <KCheckbox
            v-model="settings.notifySoundEnabled"
            :label="t('settings.notifications.sound')"
            :description="t('settings.notifications.soundDesc')"
          />
        </div>
      </section>

      <section class="s-card">
        <div class="s-card-head">
          <h2 class="s-card-title">{{ t('settings.notifications.quietHours') }}</h2>
          <KCheckbox :model-value="quietHoursEnabled" :label="t('common.enabled')" @update:model-value="setQuietHoursEnabled" />
        </div>
        <div v-if="quietHoursEnabled" class="s-row-2">
          <div class="s-field">
            <label class="s-label">{{ t('common.from') }}</label>
            <input type="time" v-model="settings.quietHoursStart" class="s-time" />
          </div>
          <div class="s-field">
            <label class="s-label">{{ t('common.to') }}</label>
            <input type="time" v-model="settings.quietHoursEnd" class="s-time" />
          </div>
        </div>
        <p v-else class="s-panel-desc">{{ t('settings.notifications.quietHoursDesc') }}</p>
      </section>

      <div class="s-actions">
        <button class="s-btn s-btn-primary" :disabled="saving" @click="save">
          {{ saving ? t('common.saving') : t('settings.notifications.saveNotifications') }}
        </button>
      </div>
    </template>
    <div v-else class="s-loading">{{ t('common.loading') }}</div>
  </div>
</template>

<style scoped>
.s-check-stack {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.s-row-2 {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14px;
}
.s-time {
  width: 100%;
  height: 36px;
  padding: 0 12px;
  border: 1px solid var(--c-border);
  border-radius: 8px;
  background: var(--c-input);
  color: var(--c-t0);
  font-size: 13px;
  font-family: var(--font);
  transition: border-color 0.15s, box-shadow 0.15s;
  box-sizing: border-box;
  color-scheme: light dark;
}
.s-time:focus {
  outline: none;
  border-color: var(--c-primary);
  box-shadow: 0 0 0 3px rgba(91, 91, 214, 0.1);
}
</style>
