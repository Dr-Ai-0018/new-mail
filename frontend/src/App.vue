<script setup lang="ts">
import { onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import AppLayout from '@/components/layout/AppLayout.vue'

const route = useRoute()
const auth = useAuthStore()

onMounted(async () => {
  await auth.tryRestore()
})
</script>

<template>
  <AppLayout v-if="route.meta.auth">
    <RouterView />
  </AppLayout>
  <RouterView v-else />
</template>
