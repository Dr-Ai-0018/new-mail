<script setup lang="ts">
import { ref, computed, watch, nextTick, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { useUiStore } from '@/stores/ui'
import { useEmailStore } from '@/stores/email'
import * as emailApi from '@/api/emails'
import type { EmailSummary } from '@/types'
import { useAppearancePrefs } from '@/composables/useAppearancePrefs'
import { useFocusTrap } from '@/composables/useFocusTrap'

const ui = useUiStore()
const emailStore = useEmailStore()
const router = useRouter()
const { toggleTheme, toggleNavMode } = useAppearancePrefs()

const inputRef = ref<HTMLInputElement | null>(null)
const cmdBoxRef = ref<HTMLElement | null>(null)
const query = ref('')

// modal focus:把 initialFocus 收敛到 input,栈顶 Tab 循环由 useFocusTrap 提供。
useFocusTrap(cmdBoxRef, computed(() => ui.commandPaletteOpen), {
  initialFocus: inputRef as unknown as import('vue').Ref<HTMLElement | null>,
})
const focusedIndex = ref(0)
const searchResults = ref<EmailSummary[]>([])
const searching = ref(false)
let searchTimer: ReturnType<typeof setTimeout> | undefined
let searchGeneration = 0

function invalidateSearch(): number {
  if (searchTimer) {
    clearTimeout(searchTimer)
    searchTimer = undefined
  }
  searching.value = false
  searchGeneration += 1
  return searchGeneration
}

interface CmdItem {
  id: string
  icon: string
  label: string
  shortcut?: string
  group: string
  action: () => void
}

const staticItems = computed<CmdItem[]>(() => {
  const items: CmdItem[] = []

  items.push(
    { id: 'nav-inbox', icon: 'inbox', label: 'Go to Inbox', shortcut: 'G I', group: 'Navigation', action: () => navigateTo('inbox') },
    { id: 'nav-starred', icon: 'star', label: 'Go to Starred', shortcut: 'G S', group: 'Navigation', action: () => navigateTo('starred') },
    { id: 'nav-sent', icon: 'send', label: 'Go to Sent', shortcut: 'G T', group: 'Navigation', action: () => navigateTo('sent') },
    { id: 'nav-drafts', icon: 'edit', label: 'Go to Drafts', shortcut: 'G D', group: 'Navigation', action: () => navigateTo('drafts') },
    { id: 'nav-archive', icon: 'archive', label: 'Go to Archive', shortcut: 'G A', group: 'Navigation', action: () => navigateTo('archive') },
    { id: 'nav-junk', icon: 'alert', label: 'Go to Junk', group: 'Navigation', action: () => navigateTo('junk') },
    { id: 'nav-trash', icon: 'trash', label: 'Go to Trash', group: 'Navigation', action: () => navigateTo('trash') },
    { id: 'act-compose', icon: 'plus', label: 'Compose new email', shortcut: 'C', group: 'Actions', action: () => { close(); ui.toggleCompose() } },
    { id: 'act-theme', icon: 'moon', label: 'Toggle theme', shortcut: '⌘D', group: 'Actions', action: () => { void toggleTheme(); close() } },
    { id: 'act-nav', icon: 'grid', label: 'Switch nav mode', shortcut: '⌘N', group: 'Actions', action: () => { void toggleNavMode(); close() } },
    { id: 'act-settings', icon: 'gear', label: 'Open Settings', group: 'Actions', action: () => { close(); router.push('/settings') } },
  )
  return items
})

// ── 上下文操作(有打开的邮件时才出现) ──
const contextItems = computed<CmdItem[]>(() => {
  const email = emailStore.selectedEmail
  if (!email) return []
  const id = email.id
  const starred = !!email.keywords?.['$flagged']
  return [
    { id: 'ctx-archive', icon: 'archive', label: 'Archive current email', shortcut: 'E', group: 'Current email', action: () => { close(); emailStore.archiveEmail(id) } },
    { id: 'ctx-star', icon: 'star', label: starred ? 'Unstar current email' : 'Star current email', shortcut: 'S', group: 'Current email', action: () => { close(); emailStore.toggleStar(id) } },
    { id: 'ctx-delete', icon: 'trash', label: 'Delete current email', shortcut: '#', group: 'Current email', action: () => { close(); emailStore.deleteEmailById(id) } },
  ]
})

// ── 模式前缀:`>` = 纯命令,`@` = 联系人,其余混合 ──
const mode = computed<'mixed' | 'command' | 'contact'>(() => {
  if (query.value.startsWith('>')) return 'command'
  if (query.value.startsWith('@')) return 'contact'
  return 'mixed'
})
const term = computed(() =>
  mode.value === 'mixed' ? query.value.trim() : query.value.slice(1).trim(),
)

/** 简版 fuzzy:子序列匹配;连续命中 +2、词首 +3,长 label 轻微降权;null = 不匹配 */
function fuzzyScore(needle: string, haystack: string): number | null {
  if (!needle) return 0
  const h = haystack.toLowerCase()
  let score = 0
  let searchFrom = 0
  let prevHit = -2
  for (const ch of needle.toLowerCase()) {
    if (ch === ' ') continue
    const idx = h.indexOf(ch, searchFrom)
    if (idx === -1) return null
    score += 1
    if (idx === prevHit + 1) score += 2
    if (idx === 0 || h[idx - 1] === ' ') score += 3
    prevHit = idx
    searchFrom = idx + 1
  }
  return score - h.length * 0.01
}

const filteredItems = computed(() => {
  const base = [...contextItems.value, ...staticItems.value]
  if (!term.value) return base
  const scored: Array<{ item: CmdItem; score: number }> = []
  for (const item of base) {
    const score = fuzzyScore(term.value, item.label)
    if (score !== null) scored.push({ item, score })
  }
  scored.sort((a, b) => b.score - a.score)
  return scored.map((s) => s.item)
})

// ── 联系人模式(@):从近期往来邮件里抽取收发件人 ──
interface ContactHit { name: string; email: string }
const contactResults = ref<ContactHit[]>([])

const contactItems = computed<CmdItem[]>(() =>
  contactResults.value.map((c) => ({
    id: `contact-${c.email}`,
    icon: 'user',
    label: c.name && c.name !== c.email ? `${c.name} <${c.email}>` : c.email,
    group: 'Contacts',
    action: () => { close(); ui.openComposeWith({ to: c.email }) },
  })),
)

const allItems = computed(() => {
  if (mode.value === 'contact') return contactItems.value
  if (mode.value === 'command') return filteredItems.value
  const emails = searchResults.value.map((e): CmdItem => ({
    id: `email-${e.id}`,
    icon: 'mail',
    label: `${e.from?.[0]?.name || e.from?.[0]?.email || '?'}: ${e.subject || '(no subject)'}`,
    group: 'Emails',
    action: () => openEmail(e.id),
  }))
  return [...filteredItems.value, ...emails]
})

const groupedItems = computed(() => {
  const groups: Record<string, CmdItem[]> = {}
  for (const item of allItems.value) {
    if (!groups[item.group]) groups[item.group] = []
    groups[item.group]!.push(item)
  }
  return groups
})

watch(() => ui.commandPaletteOpen, (open) => {
  invalidateSearch()
  if (open) {
    query.value = ''
    focusedIndex.value = 0
    searchResults.value = []
    contactResults.value = []
    nextTick(() => inputRef.value?.focus())
  } else {
    searchResults.value = []
    contactResults.value = []
  }
})

watch(query, () => {
  focusedIndex.value = 0
  const generation = invalidateSearch()
  const t = term.value
  if (mode.value === 'contact') {
    searchResults.value = []
    if (t.length >= 1) {
      searching.value = true
      searchTimer = setTimeout(() => {
        searchTimer = undefined
        void doContactSearch(t, generation)
      }, 300)
    } else {
      contactResults.value = []
    }
  } else if (mode.value === 'mixed' && t.length >= 2) {
    contactResults.value = []
    searching.value = true
    searchTimer = setTimeout(() => {
      searchTimer = undefined
      void doSearch(t, generation)
    }, 300)
  } else {
    searchResults.value = []
    contactResults.value = []
  }
})

async function doSearch(q: string, generation: number) {
  try {
    const result = await emailApi.searchEmails(q, 5)
    if (generation !== searchGeneration || !ui.commandPaletteOpen) return
    searchResults.value = result.emails
  } catch {
    if (generation !== searchGeneration || !ui.commandPaletteOpen) return
    searchResults.value = []
  } finally {
    if (generation === searchGeneration) searching.value = false
  }
}

async function doContactSearch(q: string, generation: number) {
  try {
    const result = await emailApi.searchEmails(q, 20)
    if (generation !== searchGeneration || !ui.commandPaletteOpen) return
    const ql = q.toLowerCase()
    const seen = new Map<string, ContactHit>()
    for (const e of result.emails) {
      for (const p of [...(e.from ?? []), ...(e.to ?? [])]) {
        if (!p.email || seen.has(p.email)) continue
        const name = p.name || ''
        if (name.toLowerCase().includes(ql) || p.email.toLowerCase().includes(ql)) {
          seen.set(p.email, { name, email: p.email })
        }
      }
    }
    contactResults.value = [...seen.values()].slice(0, 6)
  } catch {
    if (generation !== searchGeneration || !ui.commandPaletteOpen) return
    contactResults.value = []
  } finally {
    if (generation === searchGeneration) searching.value = false
  }
}

onUnmounted(invalidateSearch)

function close() {
  ui.commandPaletteOpen = false
}

function navigateTo(folder: string) {
  close()
  router.push(`/mail/${folder}`)
}

function openEmail(emailId: string) {
  close()
  emailStore.fetchEmailDetail(emailId)
}

function handleKeydown(e: KeyboardEvent) {
  const total = allItems.value.length
  if (!total) return
  if (e.key === 'ArrowDown') {
    e.preventDefault()
    focusedIndex.value = (focusedIndex.value + 1) % total
  } else if (e.key === 'ArrowUp') {
    e.preventDefault()
    focusedIndex.value = (focusedIndex.value - 1 + total) % total
  } else if (e.key === 'Enter') {
    e.preventDefault()
    allItems.value[focusedIndex.value]?.action()
  }
}

const iconPaths: Record<string, string> = {
  inbox: 'M22 12h-6l-2 3H10l-2-3H2 M5.45 5.11L2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z',
  send: 'M22 2L11 13 M22 2l-7 20-4-9-9-4 20-7z',
  edit: 'M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7 M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z',
  trash: 'M3 6h18 M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2',
  plus: 'M12 5v14 M5 12h14',
  moon: 'M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z',
  grid: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  mail: 'M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z M22 6l-10 7L2 6',
  star: 'M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z',
  user: 'M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2 M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z',
  archive: 'M21 8v13H3V8 M1 3h22v5H1z M10 12h4',
  alert: 'M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z M12 9v4 M12 17h.01',
  gear: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z',
}
</script>

<template>
  <Teleport to="body">
    <Transition name="cmd-overlay">
      <div v-if="ui.commandPaletteOpen" class="cmd-ov" @click.self="close">
        <Transition name="cmd-box" appear>
          <div
            ref="cmdBoxRef"
            class="cmd-box"
            role="dialog"
            aria-modal="true"
            aria-label="Command palette"
            @keydown="handleKeydown"
            @keydown.esc.stop.prevent="close"
          >
            <div class="cmd-in">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
                <circle cx="11" cy="11" r="8" /><line x1="21" y1="21" x2="16.65" y2="16.65" />
              </svg>
              <input
                ref="inputRef"
                v-model="query"
                placeholder="Search emails · > commands · @ contacts"
              />
              <span v-if="searching" class="cmd-spinner" />
            </div>
            <div class="cmd-ls">
              <template v-for="(items, group) in groupedItems" :key="group">
                <div class="cmd-g">{{ group }}</div>
                <div
                  v-for="item in items"
                  :key="item.id"
                  class="cmd-r"
                  :class="{ focused: allItems.indexOf(item) === focusedIndex }"
                  @click="item.action()"
                  @mouseenter="focusedIndex = allItems.indexOf(item)"
                >
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
                    <path :d="iconPaths[item.icon] || iconPaths['mail']" />
                  </svg>
                  <span>{{ item.label }}</span>
                  <kbd v-if="item.shortcut">{{ item.shortcut }}</kbd>
                </div>
              </template>
              <div v-if="allItems.length === 0" class="cmd-empty">No results</div>
            </div>
          </div>
        </Transition>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.cmd-ov {
  position: fixed;
  inset: 0;
  background: var(--c-overlay);
  backdrop-filter: blur(6px);
  z-index: var(--z-overlay, 200);
  display: flex;
  align-items: flex-start;
  justify-content: center;
  padding-top: 14vh;
}

.cmd-overlay-enter-active { transition: opacity 0.15s var(--ease); }
.cmd-overlay-leave-active { transition: opacity 0.1s var(--ease); }
.cmd-overlay-enter-from, .cmd-overlay-leave-to { opacity: 0; }

.cmd-box-enter-active { animation: cmdIn 0.14s var(--ease); }
.cmd-box-leave-active { animation: cmdIn 0.1s var(--ease) reverse; }
@keyframes cmdIn { from { opacity: 0; transform: scale(0.97) translateY(-5px); } }

.cmd-box {
  width: 480px;
  background: var(--c-bg2);
  border: 1px solid var(--c-border2);
  border-radius: 14px;
  box-shadow: var(--c-float-shadow);
  overflow: hidden;
}

.cmd-in {
  display: flex;
  align-items: center;
  padding: 0 14px;
  border-bottom: 1px solid var(--c-border);
}
.cmd-in svg {
  color: var(--c-t4);
  width: 16px;
  height: 16px;
  flex-shrink: 0;
}
.cmd-in input {
  flex: 1;
  height: 46px;
  border: none;
  background: none;
  outline: none;
  color: var(--c-t0);
  font-size: 14.5px;
  font-family: var(--font);
  padding: 0 10px;
}
.cmd-in input::placeholder { color: var(--c-t4); }

.cmd-spinner {
  width: 14px;
  height: 14px;
  border: 2px solid var(--c-border2);
  border-top-color: var(--c-primary);
  border-radius: 50%;
  animation: spin 0.6s linear infinite;
}
@keyframes spin { to { transform: rotate(360deg); } }

.cmd-ls {
  padding: 5px;
  max-height: 300px;
  overflow-y: auto;
}

.cmd-g {
  font-size: 10px;
  font-weight: 600;
  color: var(--c-t-meta);
  text-transform: uppercase;
  letter-spacing: 0.6px;
  padding: 7px 9px 3px;
}

.cmd-r {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 7px 9px;
  border-radius: 7px;
  cursor: pointer;
  transition: background 0.06s;
}
/* 命令面板契约:mouseenter 会把 focusedIndex 同步到光标所在行,
   所以 :hover 与 .focused 天然同源(mouse-hover 就是键盘 focus);
   Enter 或点击都执行同一行,不需要额外把两者拆开。 */
.cmd-r:hover, .cmd-r.focused { background: var(--c-hover); }
/* 键盘选中(.focused)时把行内图标染成 primary,以区别于纯路过 hover。
   不加左侧 border 条,避免"圆角卡片+彩色 border-stripe"的现成 AI 味。 */
.cmd-r.focused svg { color: var(--c-primary); }
/* 按下瞬间的按压反馈(点击命令即执行,只需要极短反馈) */
.cmd-r:active {
  background: var(--c-active);
}
.cmd-r svg {
  color: var(--c-t3);
  width: 15px;
  height: 15px;
  flex-shrink: 0;
  transition: color var(--t-fast, 0.12s) var(--ease);
}
.cmd-r span {
  font-size: 12.5px;
  color: var(--c-t1);
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.cmd-r kbd {
  margin-left: auto;
  font-family: var(--mono);
  font-size: 10px;
  color: var(--c-t-meta);
  background: var(--c-elevated);
  padding: 2px 5px;
  border-radius: 4px;
  border: 1px solid var(--c-border);
  flex-shrink: 0;
}

.cmd-empty {
  padding: 20px;
  text-align: center;
  font-size: 12.5px;
  color: var(--c-t4);
}
</style>
