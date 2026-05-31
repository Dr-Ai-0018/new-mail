<script setup lang="ts">
import { computed } from 'vue'
import { useEmailStore } from '@/stores/email'
import type { EmailSummary } from '@/types'

const emailStore = useEmailStore()

function isUnread(email: EmailSummary): boolean {
  return !email.keywords?.['$seen']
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
    <div v-if="emailStore.loadingEmails" class="list-loading">
      <div v-for="i in 5" :key="i" class="skeleton" />
    </div>

    <div v-else-if="emailStore.emailError" class="list-error">
      <p>{{ emailStore.emailError }}</p>
    </div>

    <div v-else-if="emailStore.emails.length === 0" class="list-empty">
      <p>No emails here</p>
    </div>

    <div
      v-for="email in emailStore.emails"
      :key="email.id"
      class="em"
      :class="{
        unread: isUnread(email),
        active: emailStore.selectedEmail?.id === email.id,
      }"
      @click="selectEmail(email)"
    >
      <div class="em-row1">
        <span class="em-from">{{ getSenderName(email) }}</span>
        <span class="em-time">{{ formatTime(email.receivedAt) }}</span>
      </div>
      <div class="em-subj">{{ email.subject || '(no subject)' }}</div>
      <div class="em-preview">{{ email.preview }}</div>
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
.email-list {
  flex: 1;
  overflow-y: auto;
  padding: 2px 6px;
  position: relative;
  z-index: 1;
}

.em {
  padding: 12px 14px;
  border-radius: 9px;
  cursor: pointer;
  position: relative;
  margin-bottom: 1px;
  transition: background 0.1s var(--ease), transform 0.1s var(--ease);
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
  border-radius: 9px;
  box-shadow: inset 0 0 0 1px var(--c-border2);
  pointer-events: none;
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
  color: var(--c-t3);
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
  color: var(--c-t3);
  line-height: 1.4;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.list-loading {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 8px;
}
.skeleton {
  height: 60px;
  border-radius: 9px;
  background: var(--c-bg3);
  animation: pulse 1.5s ease-in-out infinite;
}
@keyframes pulse {
  0%, 100% { opacity: 0.4; }
  50% { opacity: 0.7; }
}

.list-empty {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 200px;
  color: var(--c-t4);
  font-size: 13px;
}

.list-error {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 200px;
  padding: 24px;
  text-align: center;
  color: var(--c-danger);
  font-size: 13px;
}

.load-more {
  padding: 12px 14px;
  display: flex;
  justify-content: center;
}
.load-more-btn {
  height: 28px;
  padding: 0 16px;
  border: 1px solid var(--c-border);
  border-radius: 7px;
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
</style>
