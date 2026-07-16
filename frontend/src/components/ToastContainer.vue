<script setup lang="ts">
import { useToast } from '@/composables/useToast'

const { toasts, dismiss } = useToast()
</script>

<template>
  <Teleport to="body">
    <div class="toast-container">
      <TransitionGroup name="toast">
        <div
          v-for="t in toasts"
          :key="t.id"
          class="toast"
          @click="dismiss(t.id)"
        >
          <div class="toast-icon" :class="t.type">
            <svg v-if="t.type === 'success'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round">
              <polyline points="20 6 9 17 4 12" />
            </svg>
            <svg v-else-if="t.type === 'error'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round">
              <line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" />
            </svg>
            <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round">
              <line x1="12" y1="8" x2="12" y2="12" /><line x1="12" y1="16" x2="12.01" y2="16" />
            </svg>
          </div>
          <span>{{ t.message }}</span>
        </div>
      </TransitionGroup>
    </div>
  </Teleport>
</template>

<style scoped>
.toast-container {
  position: fixed;
  top: 16px;
  left: 50%;
  transform: translateX(-50%);
  z-index: var(--z-toast, 400);
  display: flex;
  flex-direction: column;
  gap: 8px;
  align-items: center;
  pointer-events: none;
}
.toast {
  padding: 10px 18px;
  background: var(--c-bg2);
  border: 1px solid var(--c-border2);
  border-radius: 10px;
  box-shadow: var(--c-float-shadow);
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 13px;
  color: var(--c-t1);
  font-weight: 480;
  backdrop-filter: blur(12px);
  pointer-events: auto;
  cursor: pointer;
}
.toast-icon {
  width: 20px;
  height: 20px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.toast-icon.success { background: var(--c-success-soft); color: var(--c-success); }
.toast-icon.error { background: rgba(229, 72, 77, 0.08); color: var(--c-danger); }
.toast-icon.info { background: var(--c-primary-soft); color: var(--c-primary-text); }
.toast-icon svg { width: 12px; height: 12px; }

.toast-enter-active { transition: opacity 0.3s var(--spring), transform 0.3s var(--spring); }
.toast-leave-active { transition: opacity 0.25s var(--ease), transform 0.25s var(--ease); }
.toast-enter-from { opacity: 0; transform: translateY(-12px) scale(0.96); }
.toast-leave-to { opacity: 0; transform: translateY(-8px) scale(0.97); }
</style>
