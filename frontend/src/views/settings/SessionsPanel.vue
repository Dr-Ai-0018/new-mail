<script setup lang="ts">
import { useI18n } from 'vue-i18n'
const { t } = useI18n()
</script>

<template>
  <div class="s-panel">
    <header class="s-panel-head">
      <h1 class="s-panel-title">{{ t('settings.sessions.title') }}</h1>
      <p class="s-panel-desc">{{ t('settings.sessions.description') }}</p>
    </header>

    <section class="s-card s-card-coming">
      <div class="s-coming-inner">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
          <rect x="2" y="4" width="20" height="12" rx="2" />
          <path d="M8 20h8" />
          <path d="M12 16v4" />
        </svg>
        <h3>{{ t('settings.sessions.comingWithP1') }}</h3>
        <p>{{ t('settings.sessions.p1Note') }}</p>
      </div>
    </section>
  </div>
</template>
