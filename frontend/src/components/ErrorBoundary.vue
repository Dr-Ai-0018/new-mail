<script setup lang="ts">
import { ref, onErrorCaptured } from 'vue'

const error = ref<Error | null>(null)

onErrorCaptured((err) => {
  error.value = err instanceof Error ? err : new Error(String(err))
  // 阻止继续向上冒泡，避免整个应用崩溃
  return false
})

function retry() {
  error.value = null
}

function reload() {
  window.location.reload()
}
</script>

<template>
  <div v-if="error" class="eb">
    <div class="eb-card">
      <div class="eb-icon">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <circle cx="12" cy="12" r="10" /><line x1="12" y1="8" x2="12" y2="12" /><line x1="12" y1="16" x2="12.01" y2="16" />
        </svg>
      </div>
      <div class="eb-title">出了点问题</div>
      <div class="eb-desc">这个页面遇到了意外错误，你可以重试或刷新。</div>
      <pre v-if="error.message" class="eb-detail">{{ error.message }}</pre>
      <div class="eb-actions">
        <button class="eb-btn primary" @click="retry">重试</button>
        <button class="eb-btn ghost" @click="reload">刷新页面</button>
      </div>
    </div>
  </div>
  <slot v-else />
</template>

<style scoped>
.eb {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 60vh;
  padding: 24px;
}
.eb-card {
  max-width: 420px;
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
}
.eb-icon {
  width: 48px;
  height: 48px;
  border-radius: 50%;
  background: rgba(229, 72, 77, 0.08);
  color: var(--c-danger);
  display: flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 4px;
}
.eb-icon svg { width: 24px; height: 24px; }
.eb-title { font-size: 16px; font-weight: 620; color: var(--c-t0); }
.eb-desc { font-size: 13px; color: var(--c-t2); }
.eb-detail {
  max-width: 100%;
  margin: 6px 0 0;
  padding: 8px 12px;
  font-size: 11.5px;
  color: var(--c-t3);
  background: var(--c-bg3);
  border-radius: 8px;
  white-space: pre-wrap;
  word-break: break-word;
  text-align: left;
  font-family: var(--font-mono, monospace);
}
.eb-actions { display: flex; gap: 8px; margin-top: 12px; }
.eb-btn {
  height: 32px;
  padding: 0 18px;
  border-radius: 8px;
  font-size: 12.5px;
  font-weight: 540;
  font-family: var(--font);
  cursor: pointer;
  border: 1px solid transparent;
  transition: filter 0.12s, color 0.12s, border-color 0.12s;
}
.eb-btn.primary { background: var(--c-gradient2); color: #fff; }
.eb-btn.primary:hover { filter: brightness(1.08); }
.eb-btn.ghost { background: transparent; border-color: var(--c-border); color: var(--c-t2); }
.eb-btn.ghost:hover { color: var(--c-t0); border-color: var(--c-border2); }
</style>
