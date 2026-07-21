<script setup lang="ts">
import { watch, nextTick } from 'vue'
import { useEmailStore } from '@/stores/email'
import type { EmailSummary } from '@/types'
import { prefersReducedMotion } from '@/composables/useReducedMotion'

const emailStore = useEmailStore()

// prefers-reduced-motion 时使用瞬时滚动,避免装饰性 smooth 位移。
function scrollBehavior(): ScrollBehavior {
  return prefersReducedMotion() ? 'auto' : 'smooth'
}

// 当 focusedIndex 变化时，自动滚动到可见区域
watch(
  () => emailStore.focusedIndex,
  async (idx) => {
    if (idx < 0) return
    await nextTick()
    const el = document.querySelector(`.em[data-idx="${idx}"]`)
    el?.scrollIntoView({ block: 'nearest', behavior: scrollBehavior() })
  },
)

function isUnread(email: EmailSummary): boolean {
  return !email.keywords?.['$seen']
}

function isStarred(email: EmailSummary): boolean {
  return !!email.keywords?.['$flagged']
}

function getSenderName(email: EmailSummary): string {
  const from = email.from?.[0]
  return from?.name || from?.email || 'Unknown'
}

function formatTime(dateStr?: string | null): string {
  if (!dateStr) return ''
  const date = new Date(dateStr)
  const now = new Date()
  const diffMs = now.getTime() - date.getTime()
  const diffDays = Math.floor(diffMs / (1000 * 60 * 60 * 24))

  if (diffDays === 0) {
    return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  }
  if (diffDays === 1) return 'Yesterday'
  if (diffDays < 7) {
    return date.toLocaleDateString([], { weekday: 'short' })
  }
  return date.toLocaleDateString([], { month: 'short', day: 'numeric' })
}

async function selectEmail(email: EmailSummary) {
  await emailStore.fetchEmailDetail(email.id)
  if (isUnread(email)) {
    emailStore.markEmailRead(email.id)
  }
}
</script>

<template>
  <div class="email-list">
    <!-- 批量操作工具栏 -->
    <div v-if="emailStore.batchMode" class="batch-bar">
      <label class="batch-selectall">
        <input
          type="checkbox"
          :checked="emailStore.selectedCount === emailStore.emails.length && emailStore.emails.length > 0"
          :indeterminate="emailStore.selectedCount > 0 && emailStore.selectedCount < emailStore.emails.length"
          @change="emailStore.selectAll()"
        />
        <span v-if="emailStore.selectedCount">{{ emailStore.selectedCount }} selected</span>
        <span v-else>Select all</span>
      </label>
      <div v-if="emailStore.selectedCount > 0" class="batch-actions">
        <button title="Mark read" @click="emailStore.batchMarkRead()">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
            <path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z"/>
            <polyline points="22,6 12,13 2,6"/>
          </svg>
        </button>
        <button title="Mark unread" @click="emailStore.batchMarkUnread()">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
            <circle cx="12" cy="12" r="4"/><path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z"/>
          </svg>
        </button>
        <button title="Star" @click="emailStore.batchStar()">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
            <polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2" />
          </svg>
        </button>
        <button title="Archive" @click="emailStore.batchArchive()">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
            <path d="M4 12v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8"/><polyline points="16 6 12 2 8 6"/><line x1="12" y1="2" x2="12" y2="15"/>
          </svg>
        </button>
        <button title="Delete" @click="emailStore.batchDelete()">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
            <polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>
          </svg>
        </button>
      </div>
      <button class="batch-close" @click="emailStore.toggleBatchMode()">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
          <line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>
        </svg>
      </button>
    </div>

    <!-- 加载中遮罩（覆盖在列表上方，不闪烁不抖动） -->
    <Transition name="list-fade">
      <div v-if="emailStore.loadingEmails" class="list-loading-overlay">
        <div class="list-spinner" />
      </div>
    </Transition>

    <div v-if="emailStore.emailError && !emailStore.loadingEmails" class="list-error">
      <p>{{ emailStore.emailError }}</p>
    </div>

    <div v-else-if="emailStore.emails.length === 0 && !emailStore.loadingEmails" class="list-empty">
      <p>{{ emailStore.currentFilter === 'all' ? 'No emails here' : 'No matching emails' }}</p>
    </div>

    <div
      v-for="(email, idx) in emailStore.emails"
      :key="email.id"
      :data-idx="idx"
      class="em"
      :class="{
        unread: isUnread(email),
        active: emailStore.selectedEmail?.id === email.id,
        focused: emailStore.focusedIndex === idx && emailStore.selectedEmail?.id !== email.id,
        starred: isStarred(email),
      }"
      @click="emailStore.batchMode ? emailStore.toggleSelect(email.id) : (selectEmail(email), emailStore.focusedIndex = idx)"
    >
      <input
        v-if="emailStore.batchMode"
        type="checkbox"
        class="em-checkbox"
        :checked="emailStore.selectedIds.has(email.id)"
        @click.stop="emailStore.toggleSelect(email.id)"
      />
      <div class="em-row1">
        <span class="em-from">{{ getSenderName(email) }}</span>
        <span class="em-time">{{ formatTime(email.receivedAt) }}</span>
      </div>
      <div class="em-subj">{{ email.subject || '(no subject)' }}</div>
      <div class="em-preview">{{ email.preview }}</div>

      <div class="em-act" @click.stop>
        <button title="Delete" @click="emailStore.deleteEmailById(email.id)">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
            <polyline points="3 6 5 6 21 6" /><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
          </svg>
        </button>
        <button title="Star" :class="{ 'is-starred': isStarred(email) }" @click="emailStore.toggleStar(email.id)">
          <svg viewBox="0 0 24 24" :fill="isStarred(email) ? 'currentColor' : 'none'" stroke="currentColor" stroke-width="2" stroke-linecap="round">
            <polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2" />
          </svg>
        </button>
        <button title="Archive" @click="emailStore.archiveEmail(email.id)">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
            <path d="M4 12v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8" /><polyline points="16 6 12 2 8 6" /><line x1="12" y1="2" x2="12" y2="15" />
          </svg>
        </button>
      </div>
    </div>

    <div v-if="emailStore.hasMore && !emailStore.loadingEmails" class="load-more">
      <button
        class="load-more-btn"
        :disabled="emailStore.loadingMore"
        @click="emailStore.loadMoreEmails()"
      >
        {{ emailStore.loadingMore ? 'Loading...' : 'Load more' }}
      </button>
    </div>
  </div>
</template>

<style scoped>
/* 节奏 + 圆角 token 化(骨架级,不抠视觉细节) */
.email-list {
  flex: 1;
  overflow-y: auto;
  padding: var(--sp-1, 4px) var(--sp-2, 8px);
  position: relative;
  z-index: 1;
}

/* Accessibility debt:
   .em 是 <div>,未挂 tabindex/role,不参与 Tab 焦点链。当前键盘可达路径是
   j/k → .em.focused(primary-ring),而非 :focus-visible;真实屏幕阅读器仍
   会把它当纯文本读。若未来要给 .em 加真键盘语义,需要:
     - <li> 或 <div role="option"> + tabindex 管理(-1/0 单选组)
     - Tab 焦点与 focusedIndex 联动
     - .em:focus-visible 视觉配合
   当前保持结构不变,只在现有可交互元素上补状态。 */
.em {
  padding: var(--sp-3, 12px) var(--sp-4, 16px);
  border-radius: var(--r-3, 8px);
  cursor: pointer;
  position: relative;
  margin-bottom: 1px;
  transition: background var(--t-fast, 0.12s) var(--ease), transform var(--t-fast, 0.12s) var(--ease);
}
.em:hover {
  background: var(--c-hover);
}
.em:active {
  transform: scale(0.995);
}
.em.active {
  background: var(--c-active);
}
.em.active::after {
  content: '';
  position: absolute;
  inset: 0;
  border-radius: var(--r-3, 8px);
  box-shadow: inset 0 0 0 1px var(--c-border2);
  pointer-events: none;
}
.em.focused {
  background: var(--c-hover);
}
.em.focused::after {
  content: '';
  position: absolute;
  inset: 0;
  border-radius: 9px;
  box-shadow: inset 0 0 0 1.5px var(--c-primary-ring);
  pointer-events: none;
}

.em-act {
  position: absolute;
  right: var(--sp-2, 8px);
  top: var(--sp-2, 8px);
  display: flex;
  gap: 1px;
  opacity: 0;
  transition: opacity 0.08s;
  background: var(--c-bg2);
  border-radius: var(--r-2, 6px);
  padding: 2px;
  border: 1px solid var(--c-border);
  box-shadow: var(--c-card-shadow2);
}
.em:hover .em-act,
.em:focus-within .em-act {
  opacity: 1;
}
.em-act button {
  width: 24px;
  height: 24px;
  border-radius: var(--r-1, 4px);
  border: none;
  background: transparent;
  color: var(--c-t2);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: background 0.08s, color 0.08s, transform 0.1s;
}
.em-act button:hover {
  background: var(--c-hover);
  color: var(--c-t0);
}
.em-act button:active {
  transform: scale(0.88);
}
/* 键盘 focus 可视化(Tab 到列表末尾行内操作按钮) */
.em-act button:focus-visible {
  outline: 2px solid var(--c-primary);
  outline-offset: 1px;
  background: var(--c-hover);
  color: var(--c-t0);
}
.em-act button svg {
  width: 12px;
  height: 12px;
}
.em-act button.is-starred {
  color: #f59e0b;
}
.em-act button.is-starred:hover {
  color: #d97706;
}

.em.unread .em-from {
  color: var(--c-t0);
  font-weight: 600;
}
.em.unread .em-subj {
  color: var(--c-t0);
  font-weight: 560;
}
.em.unread::before {
  content: '';
  position: absolute;
  left: 4px;
  top: 19px;
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--c-primary);
}

.em-row1 {
  display: flex;
  align-items: baseline;
  margin-bottom: 2px;
}
.em-from {
  font-size: 12.5px;
  font-weight: 460;
  color: var(--c-t1);
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.em-time {
  font-size: 11px;
  color: var(--c-t-meta);
  margin-left: 10px;
  font-variant-numeric: tabular-nums;
  flex-shrink: 0;
}
.em-subj {
  font-size: 12.5px;
  color: var(--c-t1);
  font-weight: 420;
  margin-bottom: 3px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.em-preview {
  font-size: 11.5px;
  color: var(--c-t-meta);
  line-height: 1.4;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* 加载中覆盖层 — 不闪烁、不抖动 */
.list-loading-overlay {
  position: absolute;
  inset: 0;
  z-index: 10;
  display: flex;
  align-items: center;
  justify-content: center;
  background: color-mix(in srgb, var(--c-sidebar-bg, var(--c-bg2)) 85%, transparent);
  backdrop-filter: blur(4px);
}
.list-spinner {
  width: 22px;
  height: 22px;
  border: 2px solid var(--c-border);
  border-top-color: var(--c-primary);
  border-radius: 50%;
  animation: listSpin 0.7s linear infinite;
}
@keyframes listSpin {
  to { transform: rotate(360deg); }
}

/* 过渡 */
.list-fade-enter-active { transition: opacity 0.15s; }
.list-fade-leave-active { transition: opacity 0.2s; }
.list-fade-enter-from, .list-fade-leave-to { opacity: 0; }

/* 空态仅迁颜色到可读的 --c-t-meta,不新增 gap
   (单段文字容器,加 gap 是无意义的),不动 height/font/layout。 */
.list-empty {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 200px;
  color: var(--c-t-meta);
  font-size: 13px;
}

.list-error {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 200px;
  padding: var(--sp-6, 24px);
  text-align: center;
  color: var(--c-danger);
  font-size: 13px;
}

.load-more {
  padding: var(--sp-3, 12px) var(--sp-4, 16px);
  display: flex;
  justify-content: center;
}
.load-more-btn {
  height: 28px;
  padding: 0 var(--sp-4, 16px);
  border: 1px solid var(--c-border);
  border-radius: var(--r-2, 6px);
  background: var(--c-bg2);
  color: var(--c-t2);
  font-size: 11.5px;
  font-weight: 480;
  font-family: var(--font);
  cursor: pointer;
  transition: all 0.12s var(--ease);
}
.load-more-btn:hover {
  border-color: var(--c-border2);
  color: var(--c-t0);
}
.load-more-btn:disabled {
  opacity: 0.5;
  cursor: default;
}

/* ── 批量操作 ── */
.batch-bar {
  display: flex;
  align-items: center;
  gap: var(--sp-2, 8px);
  padding: 7px var(--sp-3, 12px);
  background: var(--c-primary-soft);
  border: 1px solid var(--c-primary-ring);
  border-radius: var(--r-4, 10px);
  margin: var(--sp-1, 4px) var(--sp-2, 8px);
  position: relative;
  z-index: 2;
}
.batch-selectall {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 11.5px;
  font-weight: 500;
  color: var(--c-t1);
  cursor: pointer;
  user-select: none;
}
.batch-selectall input[type="checkbox"] {
  width: 15px;
  height: 15px;
  accent-color: var(--c-primary);
  cursor: pointer;
}
.batch-actions {
  display: flex;
  gap: 2px;
  margin-left: auto;
}
.batch-actions button {
  width: 26px;
  height: 26px;
  border-radius: var(--r-2, 6px);
  border: none;
  background: transparent;
  color: var(--c-t2);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: background 0.08s, color 0.08s;
}
.batch-actions button:hover {
  background: var(--c-bg2);
  color: var(--c-primary-text);
  box-shadow: var(--c-card-shadow2);
}
.batch-actions button:active {
  transform: scale(0.9);
}
.batch-actions button svg {
  width: 13px;
  height: 13px;
}
.batch-close {
  width: 22px;
  height: 22px;
  border-radius: var(--r-1, 4px);
  border: none;
  background: transparent;
  color: var(--c-t3);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  margin-left: 4px;
}
.batch-close:hover {
  color: var(--c-t0);
}
.batch-close svg {
  width: 12px;
  height: 12px;
}

.em-checkbox {
  width: 15px;
  height: 15px;
  accent-color: var(--c-primary);
  cursor: pointer;
  flex-shrink: 0;
  margin-right: 9px;
  float: left;
  margin-top: 2px;
}
.em.batch-selected {
  background: var(--c-primary-soft);
}
.em.batch-selected::after {
  content: '';
  position: absolute;
  inset: 0;
  border-radius: var(--r-3, 8px);
  box-shadow: inset 0 0 0 1.5px var(--c-primary-ring);
  pointer-events: none;
}
</style>
