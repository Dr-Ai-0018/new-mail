<script setup lang="ts">
import { ref, onMounted } from 'vue'
import * as emailApi from '@/api/emails'
import type { FilterRule, FilterCondition, FilterAction } from '@/api/emails'
import { useToast } from '@/composables/useToast'

const toast = useToast()

const rules = ref<FilterRule[]>([])
const loading = ref(true)
const saving = ref(false)

interface DraftRule {
  id: string | null
  name: string
  conditions: FilterCondition[]
  actions: FilterAction[]
  enabled: boolean
  priority: number
}

const draft = ref<DraftRule | null>(null)

const FIELDS: FilterCondition['field'][] = ['from', 'to', 'cc', 'bcc', 'subject']
const OPERATORS: FilterCondition['operator'][] = ['contains', 'is']
const ACTION_TYPES: FilterAction['type'][] = ['move', 'markRead', 'markUnread', 'star', 'unstar', 'discard', 'keep', 'stop']

async function load() {
  loading.value = true
  try {
    rules.value = (await emailApi.getFilters()).filters
  } catch {
    toast.error('Failed to load filters')
  } finally {
    loading.value = false
  }
}

function startCreate() {
  draft.value = {
    id: null,
    name: '',
    conditions: [{ field: 'from', operator: 'contains', value: '' }],
    actions: [{ type: 'move', value: '' }],
    enabled: true,
    priority: rules.value.length,
  }
}

function startEdit(rule: FilterRule) {
  draft.value = {
    id: rule.id,
    name: rule.name,
    conditions: rule.conditions.map((c) => ({ ...c })),
    actions: rule.actions.map((a) => ({ ...a })),
    enabled: rule.enabled,
    priority: rule.priority,
  }
}

function cancelEdit() {
  draft.value = null
}

function addCondition() {
  draft.value?.conditions.push({ field: 'from', operator: 'contains', value: '' })
}
function removeCondition(i: number) {
  draft.value?.conditions.splice(i, 1)
}
function addAction() {
  draft.value?.actions.push({ type: 'markRead' })
}
function removeAction(i: number) {
  draft.value?.actions.splice(i, 1)
}

function actionNeedsValue(type: FilterAction['type']): boolean {
  return type === 'move'
}

async function save() {
  const d = draft.value
  if (!d) return
  if (!d.name.trim()) {
    toast.error('规则名称不能为空')
    return
  }
  if (d.conditions.some((c) => !c.value.trim())) {
    toast.error('条件值不能为空')
    return
  }
  if (d.actions.some((a) => actionNeedsValue(a.type) && !a.value?.trim())) {
    toast.error('移动动作需要选择目标文件夹')
    return
  }
  saving.value = true
  const payload: emailApi.FilterRulePayload = {
    name: d.name.trim(),
    conditions: d.conditions,
    actions: d.actions.map((a) => (actionNeedsValue(a.type) ? a : { type: a.type })),
    enabled: d.enabled,
    priority: d.priority,
  }
  try {
    if (d.id) {
      await emailApi.updateFilter(d.id, payload)
      toast.success('Filter updated')
    } else {
      await emailApi.createFilter(payload)
      toast.success('Filter created')
    }
    draft.value = null
    await load()
  } catch {
    toast.error('Failed to save filter')
  } finally {
    saving.value = false
  }
}

async function remove(rule: FilterRule) {
  if (!window.confirm(`Delete filter "${rule.name}"?`)) return
  try {
    await emailApi.deleteFilter(rule.id)
    toast.success('Filter deleted')
    await load()
  } catch {
    toast.error('Failed to delete filter')
  }
}

async function toggleEnabled(rule: FilterRule) {
  try {
    await emailApi.updateFilter(rule.id, {
      name: rule.name,
      conditions: rule.conditions,
      actions: rule.actions,
      enabled: !rule.enabled,
      priority: rule.priority,
    })
    await load()
  } catch {
    toast.error('Failed to update filter')
  }
}

function summary(rule: FilterRule): string {
  const cond = rule.conditions.map((c) => `${c.field} ${c.operator} "${c.value}"`).join(' AND ')
  const act = rule.actions.map((a) => (a.value ? `${a.type}:${a.value}` : a.type)).join(', ')
  return `${cond} → ${act}`
}

onMounted(load)
</script>

<template>
  <div class="fr">
    <div class="fr-head">
      <div>
        <h2 class="sv-h2">Filter Rules</h2>
        <p class="sv-desc">Automatically organize incoming mail (server-side Sieve).</p>
      </div>
      <button v-if="!draft" class="sv-btn sv-btn-primary" @click="startCreate">Add Rule</button>
    </div>

    <div v-if="loading" class="fr-loading">Loading…</div>

    <!-- 规则列表 -->
    <div v-else-if="!draft" class="fr-list">
      <div v-if="!rules.length" class="fr-empty">No filter rules yet.</div>
      <div v-for="rule in rules" :key="rule.id" class="fr-item">
        <label class="fr-toggle">
          <input type="checkbox" :checked="rule.enabled" @change="toggleEnabled(rule)" />
        </label>
        <div class="fr-item-main">
          <div class="fr-item-name">{{ rule.name }}</div>
          <div class="fr-item-summary">{{ summary(rule) }}</div>
        </div>
        <button class="fr-icon-btn" title="Edit" @click="startEdit(rule)">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
            <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7" /><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z" />
          </svg>
        </button>
        <button class="fr-icon-btn danger" title="Delete" @click="remove(rule)">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
            <polyline points="3 6 5 6 21 6" /><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
          </svg>
        </button>
      </div>
    </div>

    <!-- 编辑器 -->
    <div v-else class="fr-editor">
      <div class="sv-field">
        <label class="sv-label">Rule name</label>
        <input v-model="draft.name" class="sv-input" placeholder="e.g. Newsletters → Archive" />
      </div>

      <div class="fr-block">
        <div class="fr-block-head">Conditions (all must match)</div>
        <div v-for="(c, i) in draft.conditions" :key="i" class="fr-row">
          <select v-model="c.field" class="sv-input fr-sel">
            <option v-for="f in FIELDS" :key="f" :value="f">{{ f }}</option>
          </select>
          <select v-model="c.operator" class="sv-input fr-sel">
            <option v-for="op in OPERATORS" :key="op" :value="op">{{ op }}</option>
          </select>
          <input v-model="c.value" class="sv-input" placeholder="value" />
          <button class="fr-icon-btn" :disabled="draft.conditions.length === 1" @click="removeCondition(i)">✕</button>
        </div>
        <button class="fr-add" @click="addCondition">+ Add condition</button>
      </div>

      <div class="fr-block">
        <div class="fr-block-head">Actions</div>
        <div v-for="(a, i) in draft.actions" :key="i" class="fr-row">
          <select v-model="a.type" class="sv-input fr-sel">
            <option v-for="t in ACTION_TYPES" :key="t" :value="t">{{ t }}</option>
          </select>
          <input v-if="actionNeedsValue(a.type)" v-model="a.value" class="sv-input" placeholder="target folder name" />
          <button class="fr-icon-btn" :disabled="draft.actions.length === 1" @click="removeAction(i)">✕</button>
        </div>
        <button class="fr-add" @click="addAction">+ Add action</button>
      </div>

      <div class="fr-row fr-row-meta">
        <label class="fr-toggle-label">
          <input type="checkbox" v-model="draft.enabled" /> Enabled
        </label>
        <label class="fr-prio">
          Priority
          <input v-model.number="draft.priority" type="number" class="sv-input fr-prio-input" min="0" />
        </label>
      </div>

      <div class="sv-actions">
        <button class="sv-btn sv-btn-primary" :disabled="saving" @click="save">{{ saving ? 'Saving…' : 'Save Rule' }}</button>
        <button class="sv-btn" @click="cancelEdit">Cancel</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.fr-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; margin-bottom: 12px; }
.fr-loading, .fr-empty { padding: 16px; color: var(--c-t3); font-size: 13px; }
.fr-list { display: flex; flex-direction: column; gap: 6px; }
.fr-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border: 1px solid var(--c-border);
  border-radius: 9px;
  background: var(--c-bg2);
}
.fr-item-main { flex: 1; min-width: 0; }
.fr-item-name { font-size: 13px; font-weight: 540; color: var(--c-t0); }
.fr-item-summary { font-size: 11.5px; color: var(--c-t3); margin-top: 2px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.fr-toggle input, .fr-toggle-label input { accent-color: var(--c-primary); cursor: pointer; }
.fr-icon-btn {
  width: 28px; height: 28px; border: none; background: transparent; color: var(--c-t3);
  border-radius: 6px; cursor: pointer; display: flex; align-items: center; justify-content: center;
  flex-shrink: 0; font-size: 13px; transition: background 0.08s, color 0.08s;
}
.fr-icon-btn:hover { background: var(--c-hover); color: var(--c-t0); }
.fr-icon-btn.danger:hover { background: rgba(229,72,77,0.08); color: var(--c-danger); }
.fr-icon-btn:disabled { opacity: 0.4; cursor: not-allowed; }
.fr-icon-btn svg { width: 14px; height: 14px; }

.fr-editor { display: flex; flex-direction: column; gap: 16px; }
.fr-block { border: 1px solid var(--c-border); border-radius: 9px; padding: 12px; }
.fr-block-head { font-size: 12px; font-weight: 560; color: var(--c-t1); margin-bottom: 8px; }
.fr-row { display: flex; align-items: center; gap: 6px; margin-bottom: 6px; }
.fr-sel { flex: 0 0 auto; width: auto; min-width: 90px; }
.fr-row .sv-input { flex: 1; }
.fr-add {
  margin-top: 4px; border: none; background: transparent; color: var(--c-primary-text);
  font-size: 12px; font-weight: 520; cursor: pointer; padding: 4px 0;
}
.fr-add:hover { text-decoration: underline; }
.fr-row-meta { gap: 18px; }
.fr-toggle-label { display: flex; align-items: center; gap: 6px; font-size: 12.5px; color: var(--c-t1); cursor: pointer; }
.fr-prio { display: flex; align-items: center; gap: 6px; font-size: 12.5px; color: var(--c-t1); }
.fr-prio-input { width: 70px; }
</style>
