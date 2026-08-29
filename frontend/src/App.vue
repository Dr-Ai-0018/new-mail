<script setup lang="ts">
import { useRoute } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import AppLayout from '@/components/layout/AppLayout.vue'
import ToastContainer from '@/components/ToastContainer.vue'
import ErrorBoundary from '@/components/ErrorBoundary.vue'

const route = useRoute()
// The router guard restores the session before the first navigation resolves,
// so mounting must not kick off a second, unlatched restore of its own.
useAuthStore()
// 确保主题在所有页面（含登录/注册）生效
useUiStore()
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
