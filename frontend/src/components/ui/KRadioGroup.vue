<script setup lang="ts" generic="T">
interface Option {
  value: T
  label: string
  description?: string
  disabled?: boolean
}

const props = withDefaults(defineProps<{
  modelValue: T
  options: Option[]
  layout?: 'grid' | 'stack'
}>(), {
  layout: 'grid',
})

const emit = defineEmits<{
  'update:modelValue': [value: T]
}>()

function pick(opt: Option) {
  if (opt.disabled) return
  emit('update:modelValue', opt.value)
}
</script>

<template>
  <div class="k-radio-group" :class="`layout-${layout}`" role="radiogroup">
    <button
      v-for="opt in options"
      :key="String(opt.value)"
      type="button"
      class="k-radio-card"
      :class="{ active: opt.value === modelValue, disabled: opt.disabled }"
      role="radio"
      :aria-checked="opt.value === modelValue"
      :disabled="opt.disabled"
      @click="pick(opt)"
    >
      <span class="k-radio-dot" :aria-hidden="true">
        <span class="k-radio-inner" />
      </span>
      <span class="k-radio-text">
        <strong class="k-radio-label">{{ opt.label }}</strong>
        <small v-if="opt.description" class="k-radio-desc">{{ opt.description }}</small>
      </span>
    </button>
  </div>
</template>

<style scoped>
.k-radio-group.layout-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  gap: 10px;
}
.k-radio-group.layout-stack {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.k-radio-card {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 12px 14px;
  background: var(--c-bg);
  border: 1.5px solid var(--c-border);
  border-radius: 10px;
  cursor: pointer;
  text-align: left;
  font-family: var(--font);
  transition: border-color 0.15s, background 0.15s, transform 0.1s;
}
.k-radio-card:hover:not(.disabled) {
  border-color: var(--c-border2);
}
.k-radio-card.active {
  border-color: var(--c-primary);
  box-shadow: 0 0 0 3px rgba(91, 91, 214, 0.12);
}
.k-radio-card.disabled { opacity: 0.5; cursor: not-allowed; }

.k-radio-dot {
  flex-shrink: 0;
  width: 16px;
  height: 16px;
  margin-top: 2px;
  border: 1.5px solid var(--c-border2);
  border-radius: 50%;
  background: var(--c-input);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: border-color 0.15s;
}
.k-radio-card.active .k-radio-dot { border-color: var(--c-primary); }
.k-radio-inner {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--c-primary);
  transform: scale(0);
  transition: transform 0.15s var(--ease);
}
.k-radio-card.active .k-radio-inner { transform: scale(1); }

.k-radio-text {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}
.k-radio-label {
  font-size: 13px;
  font-weight: 580;
  color: var(--c-t0);
}
.k-radio-desc {
  font-size: 11.5px;
  color: var(--c-t3);
  line-height: 1.45;
}
</style>
