<script setup lang="ts">
const props = withDefaults(defineProps<{
  modelValue: boolean
  disabled?: boolean
  label?: string
  description?: string
}>(), {
  disabled: false,
})

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
}>()

function toggle() {
  if (props.disabled) return
  emit('update:modelValue', !props.modelValue)
}
</script>

<template>
  <label class="k-check" :class="{ checked: modelValue, disabled }">
    <input
      type="checkbox"
      class="k-check-input"
      :checked="modelValue"
      :disabled="disabled"
      @change="toggle"
    />
    <span class="k-check-box" :aria-hidden="true">
      <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">
        <polyline points="3 8 7 12 13 5" />
      </svg>
    </span>
    <span v-if="label || description || $slots.default" class="k-check-text">
      <span v-if="label || $slots.default" class="k-check-label">
        <slot>{{ label }}</slot>
      </span>
      <span v-if="description" class="k-check-desc">{{ description }}</span>
    </span>
  </label>
</template>

<style scoped>
.k-check {
  display: inline-flex;
  align-items: flex-start;
  gap: 10px;
  cursor: pointer;
  user-select: none;
  font-family: var(--font);
}
.k-check.disabled { opacity: 0.55; cursor: not-allowed; }

.k-check-input {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  border: 0;
}

.k-check-box {
  flex-shrink: 0;
  width: 16px;
  height: 16px;
  margin-top: 1px;
  border: 1.5px solid var(--c-border2);
  border-radius: 4px;
  background: var(--c-input);
  color: transparent;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: background 0.12s, border-color 0.12s, color 0.12s;
}
.k-check-box svg { width: 12px; height: 12px; }

.k-check:hover:not(.disabled) .k-check-box {
  border-color: var(--c-primary);
}
.k-check.checked .k-check-box {
  background: var(--c-primary);
  border-color: var(--c-primary);
  color: #fff;
}
.k-check-input:focus-visible + .k-check-box {
  box-shadow: 0 0 0 3px rgba(91, 91, 214, 0.18);
}

.k-check-text {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}
.k-check-label {
  font-size: 13px;
  font-weight: 520;
  color: var(--c-t0);
  line-height: 1.35;
}
.k-check-desc {
  font-size: 12px;
  color: var(--c-t3);
  line-height: 1.45;
}
</style>
