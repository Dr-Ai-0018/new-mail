<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { senderColor, senderColorSoft, senderHue } from '@/composables/useSenderColor'
import type { EmailTab } from '@/stores/ui'

const props = defineProps<{
  tabs: EmailTab[]
  activeTabId: string | null
}>()

const emit = defineEmits<{
  select: [tabId: string]
  close: []
}>()

// 当前聚焦的卡片索引
const focusIndex = ref(
  props.tabs.findIndex(t => t.id === props.activeTabId)
)
if (focusIndex.value < 0) focusIndex.value = 0

const totalCards = computed(() => props.tabs.length)

function getCardStyle(index: number) {
  const diff = index - focusIndex.value
  const absDiff = Math.abs(diff)

  // 3D 扇形排列：聚焦居中，其余向两侧旋转退后
  const rotateY = diff * 25  // 每张偏转 25deg
  const translateZ = -absDiff * 120  // 距离越远越深
  const translateX = diff * 180  // 左右偏移
  const scale = 1 - absDiff * 0.08
  const opacity = Math.max(0.3, 1 - absDiff * 0.25)
  const zIndex = totalCards.value - absDiff

  return {
    transform: `perspective(1200px) translateX(${translateX}px) translateZ(${translateZ}px) rotateY(${rotateY}deg) scale(${scale})`,
    opacity,
    zIndex,
  }
}

function getCardGlow(tab: EmailTab) {
  const h = senderHue(tab.senderEmail)
  return `0 4px 30px hsla(${h}, 50%, 50%, 0.15)`
}

function handleKeydown(e: KeyboardEvent) {
  if (e.key === 'ArrowLeft' || (e.key === 'Tab' && e.shiftKey)) {
    e.preventDefault()
    e.stopPropagation()
    focusIndex.value = Math.max(0, focusIndex.value - 1)
  } else if (e.key === 'ArrowRight' || e.key === 'Tab') {
    e.preventDefault()
    e.stopPropagation()
    focusIndex.value = Math.min(totalCards.value - 1, focusIndex.value + 1)
  } else if (e.key === 'Enter') {
    e.preventDefault()
    e.stopPropagation()
    const tab = props.tabs[focusIndex.value]
    if (tab) emit('select', tab.id)
  } else if (e.key === 'Escape') {
    e.preventDefault()
    e.stopPropagation()
    emit('close')
  }
}

onMounted(() => document.addEventListener('keydown', handleKeydown, true))
onUnmounted(() => document.removeEventListener('keydown', handleKeydown, true))
</script>

<template>
  <div class="card-view-backdrop" @click.self="emit('close')">
    <div class="card-view-scene">
      <div
        v-for="(tab, i) in tabs"
        :key="tab.id"
        class="card-3d"
        :class="{ focused: i === focusIndex }"
        :style="getCardStyle(i)"
        @click="focusIndex = i; emit('select', tab.id)"
      >
        <div class="card-top-bar" :style="{ background: senderColorSoft(tab.senderEmail, 0.12) }">
          <span class="card-color-dot" :style="{ background: senderColor(tab.senderEmail) }" />
          <span class="card-sender">{{ tab.senderName }}</span>
        </div>
        <div class="card-body">
          <h3 class="card-subject">{{ tab.subject }}</h3>
          <p class="card-hint">Press Enter to open</p>
        </div>
        <div class="card-glow" :style="{ boxShadow: getCardGlow(tab) }" />
      </div>
    </div>
    <div class="card-view-footer">
      <span>
        <kbd>&larr;</kbd> <kbd>&rarr;</kbd> navigate &middot;
        <kbd>Enter</kbd> select &middot;
        <kbd>Esc</kbd> close
      </span>
    </div>
  </div>
</template>

<style scoped>
.card-view-backdrop {
  position: fixed;
  inset: 0;
  z-index: var(--z-overlay, 200);
  background: rgba(0, 0, 0, 0.5);
  backdrop-filter: blur(20px);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-direction: column;
}

.card-view-scene {
  position: relative;
  width: 100%;
  height: 400px;
  display: flex;
  align-items: center;
  justify-content: center;
  perspective: 1200px;
}

.card-3d {
  position: absolute;
  width: 360px;
  height: 260px;
  background: var(--c-bg);
  border: 1px solid var(--c-border2);
  border-radius: 14px;
  overflow: hidden;
  cursor: pointer;
  transition: all 0.4s cubic-bezier(0.22, 1, 0.36, 1);
  transform-style: preserve-3d;
}
.card-3d.focused {
  border-color: var(--c-primary);
  box-shadow: 0 0 0 2px var(--c-primary-soft);
}
.card-3d:hover {
  filter: brightness(1.02);
}

.card-top-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 16px;
  border-bottom: 1px solid var(--c-border);
}
.card-color-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}
.card-sender {
  font-size: 12.5px;
  font-weight: 560;
  color: var(--c-t1);
}

.card-body {
  padding: 20px 20px;
  flex: 1;
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
  text-align: center;
}
.card-subject {
  font-size: 15px;
  font-weight: 560;
  color: var(--c-t0);
  line-height: 1.4;
  margin: 0 0 16px;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.card-hint {
  font-size: 11px;
  color: var(--c-t4);
  opacity: 0;
  transition: opacity 0.2s;
}
.card-3d.focused .card-hint {
  opacity: 1;
}

.card-glow {
  position: absolute;
  inset: 0;
  border-radius: 14px;
  pointer-events: none;
  transition: box-shadow 0.4s;
}

.card-view-footer {
  margin-top: 32px;
  text-align: center;
}
.card-view-footer span {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.6);
  letter-spacing: 0.3px;
}
.card-view-footer kbd {
  display: inline-block;
  padding: 2px 6px;
  background: rgba(255, 255, 255, 0.1);
  border: 1px solid rgba(255, 255, 255, 0.15);
  border-radius: 4px;
  font-family: var(--mono);
  font-size: 10px;
  color: rgba(255, 255, 255, 0.7);
}
</style>
