<script setup lang="ts">
import { computed, onUnmounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { useUndoSend, type PendingSend } from '@/composables/useUndoSend'

const { t } = useI18n()
const { pending, nowMs, cancel, dispose } = useUndoSend()

onUnmounted(dispose)

const items = computed(() =>
  pending.value.map((p: PendingSend) => {
    const leftMs = Math.max(0, p.sendAtMs - nowMs.value)
    return {
      ...p,
      secondsLeft: Math.ceil(leftMs / 1000),
      progress: Math.max(0, Math.min(1, leftMs / p.totalMs)),
    }
  }),
)
</script>

<template>
  <Teleport to="body">
    <div class="undo-container">
      <TransitionGroup name="undo">
        <div v-for="item in items" :key="item.outboxId" class="undo-pill" :class="item.status">
          <template v-if="item.status === 'sent'">
            <svg class="undo-icon sent" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round">
              <polyline points="20 6 9 17 4 12" />
            </svg>
            <span class="undo-text">{{ t('undoSend.sent') }}</span>
          </template>
          <template v-else>
            <svg class="undo-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
              <line x1="22" y1="2" x2="11" y2="13" />
              <polygon points="22 2 15 22 11 13 2 9 22 2" />
            </svg>
            <span class="undo-text">{{ t('undoSend.countdown', { n: item.secondsLeft }) }}</span>
            <button
              class="undo-btn"
              :disabled="item.status === 'cancelling'"
              @click="cancel(item.outboxId)"
            >
              {{ item.status === 'cancelling' ? t('undoSend.cancelling') : t('undoSend.undo') }}
            </button>
            <div class="undo-progress" :style="{ transform: `scaleX(${item.progress})` }" />
          </template>
        </div>
      </TransitionGroup>
    </div>
  </Teleport>
</template>

<style scoped>
.undo-container {
  position: fixed;
  bottom: 92px;
  left: 50%;
  transform: translateX(-50%);
  z-index: var(--z-float, 300);
  display: flex;
  flex-direction: column;
  gap: 8px;
  align-items: center;
  pointer-events: none;
}

.undo-pill {
  position: relative;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  background: var(--c-bg2);
  border: 1px solid var(--c-border2);
  border-radius: 12px;
  box-shadow: var(--c-float-shadow);
  backdrop-filter: blur(12px);
  pointer-events: auto;
  overflow: hidden;
}

.undo-icon {
  width: 15px;
  height: 15px;
  color: var(--c-primary-text);
  flex-shrink: 0;
}
.undo-icon.sent { color: var(--c-success); }

.undo-text {
  font-size: 12.5px;
  color: var(--c-t1);
  font-weight: 500;
  font-variant-numeric: tabular-nums;
}

.undo-btn {
  height: 26px;
  padding: 0 12px;
  border: none;
  border-radius: 7px;
  background: var(--c-primary-soft);
  color: var(--c-primary-text);
  font-size: 12px;
  font-weight: 560;
  font-family: var(--font);
  cursor: pointer;
  transition: filter 0.1s, transform 0.1s;
}
.undo-btn:hover { filter: brightness(1.12); }
.undo-btn:active { transform: scale(0.95); }
.undo-btn:disabled { opacity: 0.6; cursor: default; }

.undo-progress {
  position: absolute;
  left: 0;
  bottom: 0;
  width: 100%;
  height: 2px;
  background: var(--c-primary);
  transform-origin: left center;
  transition: transform 0.1s linear;
}

.undo-enter-active { transition: opacity 0.25s var(--spring), transform 0.25s var(--spring); }
.undo-leave-active { transition: opacity 0.2s var(--ease), transform 0.2s var(--ease); }
.undo-enter-from { opacity: 0; transform: translateY(14px) scale(0.95); }
.undo-leave-to { opacity: 0; transform: translateY(8px) scale(0.97); }
</style>
