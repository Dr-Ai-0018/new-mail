<script setup lang="ts">
import { onMounted, ref, computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useSettings } from '@/composables/useSettings'
import { useToast } from '@/composables/useToast'
import KSelect from '@/components/ui/KSelect.vue'
import KRadioGroup from '@/components/ui/KRadioGroup.vue'

const { t } = useI18n()
const { settings, ensureLoaded, save: saveSettings } = useSettings()
const toast = useToast()
const saving = ref(false)

onMounted(async () => { await ensureLoaded() })

const remoteImageOptions = computed(() => [
  { value: 'always' as const, label: t('settings.privacy.remoteAlways'), description: t('settings.privacy.remoteAlwaysDesc') },
  { value: 'prompt' as const, label: t('settings.privacy.remotePrompt'), description: t('settings.privacy.remotePromptDesc') },
  { value: 'never'  as const, label: t('settings.privacy.remoteNever'),  description: t('settings.privacy.remoteNeverDesc') },
])

const timeoutOptions = computed(() => [
  { value: 0,    label: t('settings.privacy.timeoutNever') },
  { value: 15,   label: t('settings.privacy.timeoutMinutes', { n: 15 }) },
  { value: 30,   label: t('settings.privacy.timeoutMinutes', { n: 30 }) },
  { value: 60,   label: t('settings.privacy.timeoutHour') },
  { value: 240,  label: t('settings.privacy.timeoutHours',   { n: 4 }) },
  { value: 480,  label: t('settings.privacy.timeoutHours',   { n: 8 }) },
  { value: 1440, label: t('settings.privacy.timeoutHours',   { n: 24 }) },
])

async function save() {
  if (!settings.value) return
  saving.value = true
  try {
    await saveSettings({
      remoteImages: settings.value.remoteImages,
      sessionTimeoutMinutes: settings.value.sessionTimeoutMinutes,
    })
    toast.success(t('settings.privacy.saved'))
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
      <h1 class="s-panel-title">{{ t('settings.privacy.title') }}</h1>
      <p class="s-panel-desc">{{ t('settings.privacy.description') }}</p>
    </header>

    <template v-if="settings">
      <section class="s-card">
        <div class="s-card-head">
          <h2 class="s-card-title">{{ t('settings.privacy.remoteImages') }}</h2>
        </div>
        <p class="s-panel-desc" style="margin-bottom: 14px;">
          {{ t('settings.privacy.remoteImagesDesc') }}
        </p>
        <KRadioGroup v-model="settings.remoteImages" :options="remoteImageOptions" />
      </section>

      <section class="s-card">
        <div class="s-card-head">
          <h2 class="s-card-title">{{ t('settings.privacy.idleTimeout') }}</h2>
        </div>
        <p class="s-panel-desc" style="margin-bottom: 14px;">
          {{ t('settings.privacy.idleTimeoutDesc') }}
        </p>
        <div class="s-field">
          <KSelect v-model="settings.sessionTimeoutMinutes" :options="timeoutOptions" />
        </div>
      </section>

      <div class="s-actions">
        <button class="s-btn s-btn-primary" :disabled="saving" @click="save">
          {{ saving ? t('common.saving') : t('settings.privacy.savePrivacy') }}
        </button>
      </div>
    </template>
    <div v-else class="s-loading">{{ t('common.loading') }}</div>
  </div>
</template>
