<script setup lang="ts">
import { onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import AppLayout from '@/components/layout/AppLayout.vue'
import ToastContainer from '@/components/ToastContainer.vue'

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
    <RouterView />
  </AppLayout>
  <RouterView v-else />
  <ToastContainer />
</template>
