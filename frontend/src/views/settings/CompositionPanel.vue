<script setup lang="ts">
import { defineAsyncComponent, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { useSettings } from '@/composables/useSettings'
import { useToast } from '@/composables/useToast'
import KCheckbox from '@/components/ui/KCheckbox.vue'

const RichTextEditor = defineAsyncComponent(() => import('@/components/email/RichTextEditor.vue'))

const { t } = useI18n()
const { settings, ensureLoaded, save: saveSettings } = useSettings()
const toast = useToast()

onMounted(async () => { await ensureLoaded() })

function htmlToPlain(html: string): string {
  const tmp = document.createElement('div')
  tmp.innerHTML = html
  return (tmp.textContent || '').replace(/\u00a0/g, ' ').trim()
}

async function save() {
  if (!settings.value) return
  const html = settings.value.htmlSignature || ''
  try {
    await saveSettings({
      htmlSignature: html,
      textSignature: htmlToPlain(html),
      signatureEnabled: settings.value.signatureEnabled ?? false,
    })
    toast.success(t('settings.composition.saved'))
  } catch {
    toast.error(t('toast.saveFailed'))
  }
}
</script>

<template>
  <div class="s-panel">
    <header class="s-panel-head">
      <h1 class="s-panel-title">{{ t('settings.composition.title') }}</h1>
      <p class="s-panel-desc">{{ t('settings.composition.description') }}</p>
    </header>

    <template v-if="settings">
      <section class="s-card">
        <div class="s-card-head">
          <h2 class="s-card-title">{{ t('settings.composition.signature') }}</h2>
          <KCheckbox v-model="settings.signatureEnabled" :label="t('settings.composition.appendToNew')" />
        </div>
        <div class="s-sig-editor" :class="{ disabled: !settings.signatureEnabled }">
          <RichTextEditor v-model="settings.htmlSignature" :placeholder="t('settings.composition.signaturePlaceholder')" />
        </div>
        <div class="s-actions">
          <button class="s-btn s-btn-primary" @click="save">{{ t('settings.composition.saveSignature') }}</button>
        </div>
      </section>

      <section class="s-card s-card-coming">
        <div class="s-card-head">
          <h2 class="s-card-title">{{ t('settings.composition.moreOptions') }}</h2>
        </div>
        <p class="s-panel-desc">{{ t('settings.composition.moreNote') }}</p>
      </section>
    </template>
    <div v-else class="s-loading">{{ t('common.loading') }}</div>
  </div>
</template>
