<script setup lang="ts">
import { onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import AppLayout from '@/components/layout/AppLayout.vue'
import ToastContainer from '@/components/ToastContainer.vue'
import ErrorBoundary from '@/components/ErrorBoundary.vue'

const route = useRoute()
const auth = useAuthStore()
// 确保主题在所有页面（含登录/注册）生效
useUiStore()

onMounted(async () => {
  await auth.tryRestore()
})
</script>

<template>
  <AppLayout v-if="route.meta.auth">
    <ErrorBoundary :key="route.path">
      <RouterView />
    </ErrorBoundary>
  </AppLayout>
  <ErrorBoundary v-else :key="route.path">
    <RouterView />
  </ErrorBoundary>
  <ToastContainer />
</template>
