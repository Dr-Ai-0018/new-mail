<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useToast } from '@/composables/useToast'
import { useSettings } from '@/composables/useSettings'
import { useUiStore } from '@/stores/ui'

const { t } = useI18n()
const { settings, ensureLoaded, save: saveSettings } = useSettings()
const toast = useToast()
const ui = useUiStore()
const themeSaving = ref(false)
const navSaving = ref(false)

onMounted(async () => {
  const loaded = await ensureLoaded()
  if (!loaded) return
  if (loaded.theme === 'light' || loaded.theme === 'dark') {
    ui.theme = loaded.theme
  }
  ui.navMode = loaded.navMode
})

async function saveTheme(theme: 'light' | 'dark') {
  if (!settings.value || themeSaving.value) return
  const previousTheme = ui.theme
  ui.theme = theme
  themeSaving.value = true
  try {
    await saveSettings({ theme })
    toast.success(t('settings.appearance.saved'))
  } catch {
    ui.theme = previousTheme
    toast.error(t('toast.saveFailed'))
  } finally {
    themeSaving.value = false
  }
}

async function saveNavMode(navMode: 'dock' | 'sidebar') {
  if (!settings.value || navSaving.value) return
  const previousNavMode = ui.navMode
  ui.navMode = navMode
  navSaving.value = true
  try {
    await saveSettings({ navMode })
    toast.success(t('settings.appearance.saved'))
  } catch {
    ui.navMode = previousNavMode
    toast.error(t('toast.saveFailed'))
  } finally {
    navSaving.value = false
  }
}
</script>

<template>
  <div class="s-panel">
    <header class="s-panel-head">
      <h1 class="s-panel-title">{{ t('settings.appearance.title') }}</h1>
      <p class="s-panel-desc">{{ t('settings.appearance.description') }}</p>
    </header>

    <section class="s-card">
      <div class="s-card-head">
        <h2 class="s-card-title">{{ t('settings.appearance.theme') }}</h2>
      </div>
      <div class="s-choice-row">
        <button class="s-choice"
          :class="{ active: ui.theme === 'light' }"
          :disabled="themeSaving"
          @click="saveTheme('light')">
          <span class="s-choice-swatch swatch-light" />
          <span class="s-choice-label">{{ t('settings.appearance.themeLight') }}</span>
        </button>
        <button class="s-choice"
          :class="{ active: ui.theme === 'dark' }"
          :disabled="themeSaving"
          @click="saveTheme('dark')">
          <span class="s-choice-swatch swatch-dark" />
          <span class="s-choice-label">{{ t('settings.appearance.themeDark') }}</span>
        </button>
      </div>
      <p class="s-panel-desc">{{ t('settings.appearance.themeSystemNote') }}</p>
    </section>

    <section class="s-card">
      <div class="s-card-head">
        <h2 class="s-card-title">{{ t('settings.appearance.navigation') }}</h2>
      </div>
      <div class="s-choice-row">
        <button class="s-choice"
          :class="{ active: ui.navMode === 'dock' }"
          :disabled="navSaving"
          @click="saveNavMode('dock')">
          <span class="s-choice-preview preview-dock" />
          <span class="s-choice-label">{{ t('settings.appearance.navDock') }}</span>
        </button>
        <button class="s-choice"
          :class="{ active: ui.navMode === 'sidebar' }"
          :disabled="navSaving"
          @click="saveNavMode('sidebar')">
          <span class="s-choice-preview preview-sidebar" />
          <span class="s-choice-label">{{ t('settings.appearance.navSidebar') }}</span>
        </button>
      </div>
    </section>

    <section class="s-card s-card-coming">
      <div class="s-card-head">
        <h2 class="s-card-title">{{ t('settings.appearance.moreOptions') }}</h2>
      </div>
      <p class="s-panel-desc">{{ t('settings.appearance.moreOptionsNote') }}</p>
    </section>
  </div>
</template>

<style scoped>
.s-choice-row {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 12px;
  margin-bottom: 8px;
}

.s-choice {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 16px;
  background: var(--c-bg);
  border: 1.5px solid var(--c-border);
  border-radius: 12px;
  cursor: pointer;
  transition: border-color 0.15s, transform 0.12s;
  font-family: var(--font);
}
.s-choice:hover {
  border-color: var(--c-border2);
  transform: translateY(-1px);
}
.s-choice.active {
  border-color: var(--c-primary);
  box-shadow: 0 0 0 3px var(--c-primary-soft);
}
.s-choice:disabled {
  opacity: 0.6;
  cursor: not-allowed;
  transform: none;
}

.s-choice-swatch {
  width: 46px;
  height: 46px;
  border-radius: 10px;
  border: 1px solid var(--c-border);
}
.swatch-light { background: linear-gradient(135deg, #f7f7fa, #ffffff); }
.swatch-dark  { background: linear-gradient(135deg, #1e1e28, #101018); }

.s-choice-preview {
  width: 92px;
  height: 56px;
  border-radius: 8px;
  background: var(--c-bg);
  border: 1px solid var(--c-border);
  position: relative;
  overflow: hidden;
}
.preview-dock::after {
  content: '';
  position: absolute;
  left: 18%;
  right: 18%;
  bottom: 6px;
  height: 12px;
  background: var(--c-primary-soft);
  border-radius: 6px;
}
.preview-sidebar::after {
  content: '';
  position: absolute;
  left: 6px;
  top: 6px;
  bottom: 6px;
  width: 18px;
  background: var(--c-primary-soft);
  border-radius: 4px;
}

.s-choice-label {
  font-size: 12.5px;
  font-weight: 520;
  color: var(--c-t1);
}
</style>
