<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useSettings } from '@/composables/useSettings'
import { useToast } from '@/composables/useToast'
import KSelect from '@/components/ui/KSelect.vue'

const { t } = useI18n()
const { settings, ensureLoaded, save: saveSettings } = useSettings()
const toast = useToast()
const langSaving = ref(false)
const tzSaving = ref(false)

onMounted(async () => { await ensureLoaded() })

const languageOptions = [
  { value: 'zh-CN', label: '中文' },
  { value: 'en-US', label: 'English' },
]

const timezoneOptions = [
  { value: 'Asia/Shanghai',       label: 'Asia / Shanghai',       hint: 'UTC+8' },
  { value: 'Asia/Tokyo',          label: 'Asia / Tokyo',          hint: 'UTC+9' },
  { value: 'America/New_York',    label: 'America / New York',    hint: 'UTC-5' },
  { value: 'America/Los_Angeles', label: 'America / Los Angeles', hint: 'UTC-8' },
  { value: 'Europe/London',       label: 'Europe / London',       hint: 'UTC+0' },
  { value: 'Europe/Berlin',       label: 'Europe / Berlin',       hint: 'UTC+1' },
]

async function saveLanguage(value: string) {
  if (!settings.value) return
  langSaving.value = true
  try {
    await saveSettings({ language: value })
    toast.success(t('settings.language.languageSaved'))
  } catch {
    toast.error(t('toast.saveFailed'))
  } finally {
    langSaving.value = false
  }
}

async function saveTimezone() {
  if (!settings.value) return
  tzSaving.value = true
  try {
    await saveSettings({ timezone: settings.value.timezone })
    toast.success(t('settings.language.timezoneSaved'))
  } catch {
    toast.error(t('toast.saveFailed'))
  } finally {
    tzSaving.value = false
  }
}
</script>

<template>
  <div class="s-panel">
    <header class="s-panel-head">
      <h1 class="s-panel-title">{{ t('settings.language.title') }}</h1>
      <p class="s-panel-desc">{{ t('settings.language.description') }}</p>
    </header>

    <template v-if="settings">
      <section class="s-card">
        <div class="s-card-head">
          <h2 class="s-card-title">{{ t('settings.language.language') }}</h2>
        </div>
        <div class="s-field">
          <KSelect
            :model-value="settings.language"
            :options="languageOptions"
            :disabled="langSaving"
            @update:model-value="saveLanguage"
          />
        </div>
      </section>

      <section class="s-card">
        <div class="s-card-head">
          <h2 class="s-card-title">{{ t('settings.language.timezone') }}</h2>
        </div>
        <div class="s-field">
          <KSelect v-model="settings.timezone" :options="timezoneOptions" />
        </div>
        <div class="s-actions">
          <button class="s-btn s-btn-primary" :disabled="tzSaving" @click="saveTimezone">
            {{ tzSaving ? t('common.saving') : t('common.save') }}
          </button>
        </div>
      </section>

      <section class="s-card s-card-coming">
        <div class="s-card-head">
          <h2 class="s-card-title">{{ t('settings.language.dateFormatComing') }}</h2>
        </div>
        <p class="s-panel-desc">{{ t('settings.language.dateFormatNote') }}</p>
      </section>
    </template>
    <div v-else class="s-loading">{{ t('common.loading') }}</div>
  </div>
</template>
