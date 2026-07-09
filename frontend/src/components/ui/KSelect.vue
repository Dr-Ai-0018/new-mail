<script setup lang="ts" generic="T">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

interface Option {
  value: T
  label: string
  disabled?: boolean
  hint?: string
}

const props = withDefaults(defineProps<{
  modelValue: T
  options: Option[]
  placeholder?: string
  disabled?: boolean
  size?: 'sm' | 'md'
}>(), {
  placeholder: 'Select…',
  disabled: false,
  size: 'md',
})

const emit = defineEmits<{
  'update:modelValue': [value: T]
}>()

const open = ref(false)
const rootRef = ref<HTMLElement | null>(null)
const panelRef = ref<HTMLElement | null>(null)
const flipUp = ref(false)
const focusIndex = ref(-1)

const currentIndex = computed(() =>
  props.options.findIndex((o) => o.value === props.modelValue)
)
const currentOption = computed(() =>
  currentIndex.value >= 0 ? props.options[currentIndex.value] : null
)

async function toggle() {
  if (props.disabled) return
  open.value = !open.value
  if (open.value) {
    focusIndex.value = currentIndex.value >= 0 ? currentIndex.value : 0
    await nextTick()
    positionPanel()
    scrollFocusedIntoView()
  }
}

function close() {
  open.value = false
  focusIndex.value = -1
}

function positionPanel() {
  const root = rootRef.value
  const panel = panelRef.value
  if (!root || !panel) return
  const rootRect = root.getBoundingClientRect()
  const spaceBelow = window.innerHeight - rootRect.bottom
  const spaceAbove = rootRect.top
  const wantH = panel.offsetHeight
  flipUp.value = spaceBelow < wantH + 8 && spaceAbove > spaceBelow
}

function scrollFocusedIntoView() {
  const panel = panelRef.value
  if (!panel) return
  const el = panel.querySelector<HTMLElement>(`[data-i="${focusIndex.value}"]`)
  el?.scrollIntoView({ block: 'nearest' })
}

function selectAt(i: number) {
  const opt = props.options[i]
  if (!opt || opt.disabled) return
  emit('update:modelValue', opt.value)
  close()
}

function onKeydown(e: KeyboardEvent) {
  if (props.disabled) return
  if (!open.value) {
    if (e.key === 'Enter' || e.key === ' ' || e.key === 'ArrowDown') {
      e.preventDefault()
      toggle()
    }
    return
  }
  const total = props.options.length
  if (e.key === 'Escape') { e.preventDefault(); close(); return }
  if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); selectAt(focusIndex.value); return }
  if (e.key === 'ArrowDown') {
    e.preventDefault()
    let i = focusIndex.value
    for (let n = 0; n < total; n++) {
      i = (i + 1) % total
      if (!props.options[i]?.disabled) break
    }
    focusIndex.value = i
    scrollFocusedIntoView()
    return
  }
  if (e.key === 'ArrowUp') {
    e.preventDefault()
    let i = focusIndex.value
    for (let n = 0; n < total; n++) {
      i = (i - 1 + total) % total
      if (!props.options[i]?.disabled) break
    }
    focusIndex.value = i
    scrollFocusedIntoView()
    return
  }
  if (e.key === 'Home') { e.preventDefault(); focusIndex.value = 0; scrollFocusedIntoView(); return }
  if (e.key === 'End') { e.preventDefault(); focusIndex.value = total - 1; scrollFocusedIntoView(); return }
}

function onDocClick(e: MouseEvent) {
  if (!open.value) return
  const root = rootRef.value
  if (root && !root.contains(e.target as Node)) close()
}

// 页面级滚动关闭（scroll 事件不冒泡，用捕获监听 window），
// 但忽略 select 内部（选项列表自己滚动）触发的 scroll。
function onScroll(e: Event) {
  if (!open.value) return
  const root = rootRef.value
  if (root && root.contains(e.target as Node)) return
  close()
}

watch(() => props.modelValue, () => {
  if (open.value) focusIndex.value = currentIndex.value
})

onMounted(() => {
  document.addEventListener('click', onDocClick, true)
  window.addEventListener('resize', close)
  window.addEventListener('scroll', onScroll, true)
})
onBeforeUnmount(() => {
  document.removeEventListener('click', onDocClick, true)
  window.removeEventListener('resize', close)
  window.removeEventListener('scroll', onScroll, true)
})
</script>

<template>
  <div ref="rootRef" class="k-select" :class="[`size-${size}`, { open, disabled }]" @keydown="onKeydown">
    <button
      type="button"
      class="k-trigger"
      :disabled="disabled"
      :aria-haspopup="'listbox'"
      :aria-expanded="open"
      @click="toggle"
    >
      <span class="k-value" :class="{ placeholder: !currentOption }">
        {{ currentOption?.label ?? placeholder }}
      </span>
      <span class="k-caret" :class="{ up: open && !flipUp }">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <polyline points="6 9 12 15 18 9" />
        </svg>
      </span>
    </button>

    <Transition name="k-panel">
      <div
        v-if="open"
        ref="panelRef"
        class="k-panel"
        :class="{ 'flip-up': flipUp }"
        role="listbox"
      >
        <button
          v-for="(opt, i) in options"
          :key="i"
          type="button"
          class="k-opt"
          :class="{
            active: i === currentIndex,
            focused: i === focusIndex,
            disabled: opt.disabled,
          }"
          :data-i="i"
          :disabled="opt.disabled"
          role="option"
          :aria-selected="i === currentIndex"
          @click="selectAt(i)"
          @mouseenter="focusIndex = i"
        >
          <span class="k-opt-label">{{ opt.label }}</span>
          <span v-if="opt.hint" class="k-opt-hint">{{ opt.hint }}</span>
          <svg v-if="i === currentIndex" class="k-opt-check" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
            <polyline points="20 6 9 17 4 12" />
          </svg>
        </button>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.k-select {
  position: relative;
  width: 100%;
  font-family: var(--font);
}

.k-trigger {
  width: 100%;
  height: 36px;
  padding: 0 10px 0 12px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  background: var(--c-input);
  border: 1px solid var(--c-border);
  border-radius: 8px;
  color: var(--c-t0);
  font-size: 13px;
  font-family: inherit;
  cursor: pointer;
  text-align: left;
  transition: border-color 0.15s, box-shadow 0.15s, background 0.15s;
}
.k-select.size-sm .k-trigger { height: 30px; font-size: 12.5px; }
.k-trigger:hover:not(:disabled) {
  border-color: var(--c-border2);
}
.k-select.open .k-trigger,
.k-trigger:focus-visible {
  outline: none;
  border-color: var(--c-primary);
  box-shadow: 0 0 0 3px rgba(91, 91, 214, 0.12);
}
.k-select.disabled .k-trigger {
  opacity: 0.55;
  cursor: not-allowed;
}

.k-value { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.k-value.placeholder { color: var(--c-t4); }

.k-caret {
  flex-shrink: 0;
  color: var(--c-t3);
  transition: transform 0.2s var(--ease);
}
.k-caret.up { transform: rotate(180deg); }
.k-caret svg { width: 14px; height: 14px; display: block; }

.k-panel {
  position: absolute;
  left: 0;
  right: 0;
  top: calc(100% + 6px);
  z-index: 120;
  max-height: 260px;
  overflow-y: auto;
  padding: 4px;
  background: var(--c-bg);
  border: 1px solid var(--c-border2);
  border-radius: 10px;
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.12), 0 2px 6px rgba(0, 0, 0, 0.06);
  display: flex;
  flex-direction: column;
  gap: 1px;
}
.k-panel.flip-up {
  top: auto;
  bottom: calc(100% + 6px);
}

.k-opt {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 10px;
  background: transparent;
  border: none;
  border-radius: 6px;
  color: var(--c-t1);
  font-size: 13px;
  font-family: inherit;
  cursor: pointer;
  text-align: left;
  transition: background 0.1s, color 0.1s;
}
.k-opt.focused {
  background: var(--c-primary-soft);
  color: var(--c-t0);
}
.k-opt.active { color: var(--c-primary-text); font-weight: 560; }
.k-opt.disabled { opacity: 0.4; cursor: not-allowed; }
.k-opt-label { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.k-opt-hint {
  font-size: 11px;
  color: var(--c-t4);
  flex-shrink: 0;
  font-family: var(--mono);
}
.k-opt-check {
  width: 14px;
  height: 14px;
  color: var(--c-primary-text);
  flex-shrink: 0;
}

.k-panel-enter-active { animation: kPanelIn 0.15s var(--ease); }
.k-panel-leave-active { animation: kPanelIn 0.1s var(--ease) reverse; }
@keyframes kPanelIn {
  from { opacity: 0; transform: translateY(-4px) scale(0.98); }
  to   { opacity: 1; transform: translateY(0) scale(1); }
}
.k-panel.flip-up.k-panel-enter-from,
.k-panel.flip-up.k-panel-leave-to {
  transform: translateY(4px) scale(0.98);
}
</style>
