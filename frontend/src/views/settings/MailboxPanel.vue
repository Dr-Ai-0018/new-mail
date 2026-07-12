<script setup lang="ts">
import { onMounted, ref, computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useSettings } from '@/composables/useSettings'
import { useToast } from '@/composables/useToast'
import KSelect from '@/components/ui/KSelect.vue'
import KCheckbox from '@/components/ui/KCheckbox.vue'

const { t } = useI18n()
const { settings, ensureLoaded, save: saveSettings } = useSettings()
const toast = useToast()
const saving = ref(false)

onMounted(async () => { await ensureLoaded() })

const perPageOptions = computed(() =>
  [10, 25, 50, 100].map((n) => ({ value: n, label: t('settings.mailbox.perPage', { n }) }))
)

const markReadOptions = computed(() => [
  { value: 0, label: t('settings.mailbox.markReadImmediate') },
  ...[1500, 3000, 5000].map((ms) => ({
    value: ms,
    label: t('settings.mailbox.markReadAfter', { n: ms / 1000 }),
  })),
])

const sendDelayOptions = computed(() => [
  { value: 0, label: t('settings.mailbox.sendDelayOff') },
  ...[5, 10, 20, 30, 60].map((s) => ({
    value: s,
    label: t('settings.mailbox.sendDelaySeconds', { n: s }),
  })),
])

async function save() {
  if (!settings.value) return
  saving.value = true
  try {
    await saveSettings({
      emailsPerPage: settings.value.emailsPerPage,
      threadingEnabled: settings.value.threadingEnabled,
      markReadDelayMs: settings.value.markReadDelayMs,
      sendDelaySeconds: settings.value.sendDelaySeconds,
      shortcutsEnabled: settings.value.shortcutsEnabled,
    })
    toast.success(t('settings.mailbox.saved'))
  } catch {
    toast.error(t('toast.saveFailed'))
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="s-panel">
    <header class="s-panel-head">
      <h1 class="s-panel-title">{{ t('settings.mailbox.title') }}</h1>
      <p class="s-panel-desc">{{ t('settings.mailbox.description') }}</p>
    </header>

    <template v-if="settings">
      <section class="s-card">
        <div class="s-card-head">
          <h2 class="s-card-title">{{ t('settings.mailbox.list') }}</h2>
        </div>
        <div class="s-field">
          <label class="s-label">{{ t('settings.mailbox.emailsPerPage') }}</label>
          <KSelect v-model="settings.emailsPerPage" :options="perPageOptions" />
        </div>
      </section>

      <section class="s-card">
        <div class="s-card-head">
          <h2 class="s-card-title">{{ t('settings.mailbox.reading') }}</h2>
        </div>
        <div class="s-check-stack">
          <KCheckbox
            v-model="settings.threadingEnabled"
            :label="t('settings.mailbox.threading')"
            :description="t('settings.mailbox.threadingDesc')"
          />
        </div>
        <div class="s-field">
          <label class="s-label">{{ t('settings.mailbox.markReadDelay') }}</label>
          <KSelect v-model="settings.markReadDelayMs" :options="markReadOptions" />
        </div>
      </section>

      <section class="s-card">
        <div class="s-card-head">
          <h2 class="s-card-title">{{ t('settings.mailbox.sending') }}</h2>
        </div>
        <div class="s-field">
          <label class="s-label">{{ t('settings.mailbox.sendDelay') }}</label>
          <KSelect v-model="settings.sendDelaySeconds" :options="sendDelayOptions" />
          <p class="s-hint">{{ t('settings.mailbox.sendDelayDesc') }}</p>
        </div>
      </section>

      <section class="s-card">
        <div class="s-card-head">
          <h2 class="s-card-title">{{ t('settings.mailbox.shortcuts') }}</h2>
        </div>
        <div class="s-check-stack">
          <KCheckbox
            v-model="settings.shortcutsEnabled"
            :label="t('settings.mailbox.shortcutsToggle')"
            :description="t('settings.mailbox.shortcutsDesc')"
          />
        </div>
      </section>

      <div class="s-actions">
        <button class="s-btn s-btn-primary" :disabled="saving" @click="save">
          {{ saving ? t('common.saving') : t('common.save') }}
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
.s-hint {
  margin-top: 6px;
  font-size: 12px;
  color: var(--c-t3);
}
</style>
