<script setup lang="ts">
import { defineAsyncComponent } from 'vue'
import { useI18n } from 'vue-i18n'

const { t } = useI18n()
const FilterRules = defineAsyncComponent(() => import('@/components/settings/FilterRules.vue'))
</script>

<template>
  <div class="s-panel">
    <header class="s-panel-head">
      <h1 class="s-panel-title">{{ t('settings.filters.title') }}</h1>
      <p class="s-panel-desc">{{ t('settings.filters.description') }}</p>
    </header>

    <section class="s-card s-card-flush">
      <FilterRules />
    </section>
  </div>
</template>
