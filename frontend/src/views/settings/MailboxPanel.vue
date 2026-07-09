<script setup lang="ts">
import { onMounted, ref, computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useSettings } from '@/composables/useSettings'
import { useToast } from '@/composables/useToast'
import KSelect from '@/components/ui/KSelect.vue'

const { t } = useI18n()
const { settings, ensureLoaded, save: saveSettings } = useSettings()
const toast = useToast()
const saving = ref(false)

onMounted(async () => { await ensureLoaded() })

const perPageOptions = computed(() =>
  [10, 25, 50, 100].map((n) => ({ value: n, label: t('settings.mailbox.perPage', { n }) }))
)

async function save() {
  if (!settings.value) return
  saving.value = true
  try {
    await saveSettings({ emailsPerPage: settings.value.emailsPerPage })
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
        <div class="s-actions">
          <button class="s-btn s-btn-primary" :disabled="saving" @click="save">
            {{ saving ? t('common.saving') : t('common.save') }}
          </button>
        </div>
      </section>

      <section class="s-card s-card-coming">
        <div class="s-card-head">
          <h2 class="s-card-title">{{ t('settings.mailbox.more') }}</h2>
        </div>
        <p class="s-panel-desc">{{ t('settings.mailbox.moreNote') }}</p>
      </section>
    </template>
    <div v-else class="s-loading">{{ t('common.loading') }}</div>
  </div>
</template>
