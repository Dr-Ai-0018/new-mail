<script setup lang="ts">
import { onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import AppLayout from '@/components/layout/AppLayout.vue'

const route = useRoute()
const auth = useAuthStore()
const ui = useUiStore()

onMounted(async () => {
  ui.toggleTheme // trigger init watchers
  await auth.tryRestore()
})
</script>

<template>
  <AppLayout v-if="route.meta.auth">
    <RouterView />
  </AppLayout>
  <RouterView v-else />
</template>
