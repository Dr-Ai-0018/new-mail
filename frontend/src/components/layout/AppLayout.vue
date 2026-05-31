<script setup lang="ts">
import { onMounted, onUnmounted } from 'vue'
import SidebarNav from './SidebarNav.vue'
import DockNav from './DockNav.vue'
import TopBar from './TopBar.vue'
import ComposeModal from '@/components/email/ComposeModal.vue'
import CommandPalette from './CommandPalette.vue'
import { useUiStore } from '@/stores/ui'

const ui = useUiStore()

function handleKeydown(e: KeyboardEvent) {
  const meta = e.metaKey || e.ctrlKey
  if (meta && e.key === 'k') {
    e.preventDefault()
    ui.toggleCommandPalette()
  }
  if (meta && e.key === 'n') {
    e.preventDefault()
    ui.toggleNavMode()
  }
  if (e.key === 'Escape') {
    ui.closeAllOverlays()
  }
  if (
    e.key === 'c' &&
    !meta &&
    !(e.target instanceof HTMLInputElement) &&
    !(e.target instanceof HTMLTextAreaElement)
  ) {
    ui.toggleCompose()
  }
}

onMounted(() => document.addEventListener('keydown', handleKeydown))
onUnmounted(() => document.removeEventListener('keydown', handleKeydown))
</script>

<template>
  <div class="app-layout">
    <SidebarNav />
    <div class="app-main">
      <TopBar />
      <slot />
    </div>
    <DockNav />
    <ComposeModal />
    <CommandPalette />
  </div>
</template>

<style scoped>
.app-layout {
  display: flex;
  width: 100%;
  height: 100vh;
  overflow: hidden;
}

.app-main {
  flex: 1;
  display: flex;
  overflow: hidden;
  position: relative;
}
</style>
