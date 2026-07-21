<script setup lang="ts">
import { computed, ref } from 'vue'
import { useUiStore } from '@/stores/ui'
import { useFocusTrap } from '@/composables/useFocusTrap'

const ui = useUiStore()

const shPanelRef = ref<HTMLElement | null>(null)
const shCloseRef = ref<HTMLElement | null>(null)

// modal focus:role/aria-modal 挂 .sh-panel(非 .sh-overlay),
// initialFocus 交给关闭 x;Esc 由 @keydown.esc.stop.prevent 拦在 modal 内。
useFocusTrap(shPanelRef, computed(() => ui.shortcutsHelpOpen), {
  initialFocus: shCloseRef,
})

const sections = [
  {
    title: 'Navigation',
    shortcuts: [
      { keys: ['j', '↓'], desc: 'Next email' },
      { keys: ['k', '↑'], desc: 'Previous email' },
      { keys: ['Enter', 'o'], desc: 'Open email' },
      { keys: ['x'], desc: 'Select email' },
      { keys: ['l'], desc: 'List drawer' },
      { keys: ['`'], desc: 'Card view' },
    ],
  },
  {
    title: 'Go to folder',
    shortcuts: [
      { keys: ['g', 'i'], desc: 'Inbox' },
      { keys: ['g', 's'], desc: 'Starred' },
      { keys: ['g', 't'], desc: 'Sent' },
      { keys: ['g', 'd'], desc: 'Drafts' },
      { keys: ['g', 'a'], desc: 'Archive' },
    ],
  },
  {
    title: 'Actions',
    shortcuts: [
      { keys: ['r'], desc: 'Reply' },
      { keys: ['a'], desc: 'Reply all' },
      { keys: ['f'], desc: 'Forward' },
      { keys: ['s'], desc: 'Star / Unstar' },
      { keys: ['u'], desc: 'Read / Unread' },
      { keys: ['e'], desc: 'Archive' },
      { keys: ['#'], desc: 'Delete' },
    ],
  },
  {
    title: 'Global',
    shortcuts: [
      { keys: ['c'], desc: 'Compose' },
      { keys: ['/', '⌘K'], desc: 'Search / Palette' },
      { keys: ['⌘D'], desc: 'Toggle theme' },
      { keys: ['⌘N'], desc: 'Toggle nav' },
      { keys: ['Esc'], desc: 'Close overlay' },
      { keys: ['?'], desc: 'This help' },
    ],
  },
]
</script>

<template>
  <Transition name="sh">
    <div v-if="ui.shortcutsHelpOpen" class="sh-overlay" @click.self="ui.toggleShortcutsHelp()">
      <div
        ref="shPanelRef"
        class="sh-panel"
        role="dialog"
        aria-modal="true"
        aria-labelledby="sh-head-title"
        @keydown.esc.stop.prevent="ui.toggleShortcutsHelp()"
      >
        <div class="sh-head">
          <h2 id="sh-head-title">Keyboard Shortcuts</h2>
          <button ref="shCloseRef" class="sh-close" @click="ui.toggleShortcutsHelp()">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
              <line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </div>
        <div class="sh-body">
          <div v-for="section in sections" :key="section.title" class="sh-section">
            <h3>{{ section.title }}</h3>
            <div v-for="s in section.shortcuts" :key="s.desc" class="sh-row">
              <div class="sh-keys">
                <kbd v-for="key in s.keys" :key="key">{{ key }}</kbd>
              </div>
              <span class="sh-desc">{{ s.desc }}</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  </Transition>
</template>

<style scoped>
.sh-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.4);
  backdrop-filter: blur(4px);
  z-index: var(--z-overlay, 200);
  display: flex;
  align-items: center;
  justify-content: center;
}

.sh-panel {
  width: 560px;
  max-width: calc(100vw - 40px);
  max-height: calc(100vh - 80px);
  background: var(--c-bg2);
  border: 1px solid var(--c-border2);
  border-radius: 16px;
  box-shadow: var(--c-float-shadow);
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.sh-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 18px 22px 14px;
  border-bottom: 1px solid var(--c-border);
}
.sh-head h2 {
  font-size: 15px;
  font-weight: 620;
  color: var(--c-t0);
  letter-spacing: -0.2px;
}
.sh-close {
  width: 28px;
  height: 28px;
  border-radius: 7px;
  border: 1px solid var(--c-border);
  background: var(--c-bg2);
  color: var(--c-t2);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.1s;
}
.sh-close:hover {
  color: var(--c-t0);
  border-color: var(--c-border2);
}
.sh-close svg {
  width: 14px;
  height: 14px;
}

.sh-body {
  padding: 16px 22px 22px;
  overflow-y: auto;
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 18px 28px;
}

.sh-section h3 {
  font-size: 10.5px;
  font-weight: 600;
  color: var(--c-t3);
  text-transform: uppercase;
  letter-spacing: 0.6px;
  margin-bottom: 10px;
}

.sh-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 7px;
}

.sh-keys {
  display: flex;
  gap: 3px;
  flex-shrink: 0;
}
.sh-keys kbd {
  min-width: 22px;
  height: 22px;
  padding: 0 6px;
  border: 1px solid var(--c-border2);
  border-radius: 5px;
  background: var(--c-bg3);
  color: var(--c-t1);
  font-family: var(--mono);
  font-size: 10.5px;
  font-weight: 500;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.06);
}

.sh-desc {
  font-size: 12px;
  color: var(--c-t2);
  white-space: nowrap;
}

/* Transition */
.sh-enter-active {
  animation: shIn 0.2s var(--spring);
}
.sh-leave-active {
  animation: shIn 0.14s var(--ease) reverse;
}
@keyframes shIn {
  from {
    opacity: 0;
    transform: scale(0.95) translateY(10px);
  }
}

@media (max-width: 600px) {
  .sh-body {
    grid-template-columns: 1fr;
    gap: 14px;
  }
}
</style>
