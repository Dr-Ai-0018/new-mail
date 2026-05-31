<script setup lang="ts">
import { computed } from 'vue'
import DOMPurify from 'dompurify'
import { useEmailStore } from '@/stores/email'
import { useUiStore } from '@/stores/ui'

const emailStore = useEmailStore()
const ui = useUiStore()

const email = computed(() => emailStore.selectedEmail)

const senderName = computed(() => {
  const from = email.value?.from?.[0]
  return from?.name || from?.email || 'Unknown'
})

const senderEmail = computed(() => {
  return email.value?.from?.[0]?.email || ''
})

const senderInitials = computed(() => {
  const name = senderName.value
  const parts = name.split(/\s+/)
  if (parts.length >= 2 && parts[0] && parts[1]) {
    return (parts[0][0]! + parts[1][0]!).toUpperCase()
  }
  return name.slice(0, 2).toUpperCase()
})

const recipients = computed(() => {
  return email.value?.to?.map((r) => r.email).join(', ') || ''
})

const formattedDate = computed(() => {
  const d = email.value?.receivedAt
  if (!d) return ''
  return new Date(d).toLocaleDateString([], {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
})

const sanitizedBodyHtml = computed(() => {
  if (!email.value?.bodyValues) return ''

  let raw = ''
  const htmlParts = email.value.htmlBody
  if (htmlParts?.length) {
    const partId = htmlParts[0]?.partId
    if (partId && email.value.bodyValues[partId]) {
      raw = email.value.bodyValues[partId]!.value
    }
  }

  if (!raw) {
    const textParts = email.value.textBody
    if (textParts?.length) {
      const partId = textParts[0]?.partId
      if (partId && email.value.bodyValues[partId]) {
        const text = email.value.bodyValues[partId]!.value
        raw = text
          .split('\n')
          .map((line) => `<p>${escapeHtml(line) || '&nbsp;'}</p>`)
          .join('')
      }
    }
  }

  if (!raw) return ''

  return DOMPurify.sanitize(raw, {
    FORBID_TAGS: ['script', 'iframe', 'object', 'embed', 'form'],
    FORBID_ATTR: ['onerror', 'onload', 'onclick', 'onmouseover'],
    ADD_ATTR: ['target', 'rel'],
  })
})

function escapeHtml(str: string): string {
  return str
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
}

function getPlainTextBody(): string {
  if (!email.value?.bodyValues) return ''
  const textParts = email.value.textBody
  if (textParts?.length) {
    const partId = textParts[0]?.partId
    if (partId && email.value.bodyValues[partId]) {
      return email.value.bodyValues[partId]!.value
    }
  }
  return email.value.preview ?? ''
}

function handleReply() {
  if (!email.value) return
  const from = email.value.from?.[0]
  const originalBody = getPlainTextBody()
  const quoted = originalBody
    .split('\n')
    .map((l) => `> ${l}`)
    .join('\n')

  ui.openComposeWith({
    to: from?.email ?? '',
    subject: `Re: ${email.value.subject ?? ''}`,
    body: `\n\n--- Original Message ---\n${quoted}`,
    inReplyToId: email.value.id,
  })
}

function handleForward() {
  if (!email.value) return
  const originalBody = getPlainTextBody()

  ui.openComposeWith({
    to: '',
    subject: `Fwd: ${email.value.subject ?? ''}`,
    body: `\n\n--- Forwarded Message ---\nFrom: ${senderName.value} <${senderEmail.value}>\nDate: ${formattedDate.value}\nSubject: ${email.value.subject ?? ''}\n\n${originalBody}`,
  })
}
</script>

<template>
  <div v-if="emailStore.loadingDetail" class="rd-loading">
    <div class="skeleton-title" />
    <div class="skeleton-meta" />
    <div class="skeleton-body" />
  </div>

  <div v-else-if="emailStore.detailError" class="rd-error">
    {{ emailStore.detailError }}
  </div>

  <div v-else-if="email" class="rd">
    <div class="rd-bar">
      <button class="rd-btn" @click="handleReply">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
          <polyline points="9 17 4 12 9 7" /><path d="M20 18v-2a4 4 0 0 0-4-4H4" />
        </svg>
        Reply
      </button>
      <button class="rd-btn" @click="handleForward">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
          <polyline points="15 17 20 12 15 7" /><path d="M4 18v-2a4 4 0 0 1 4-4h12" />
        </svg>
        Forward
      </button>
      <button class="rd-btn" @click="emailStore.deleteSelectedEmail()">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
          <polyline points="3 6 5 6 21 6" />
          <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
        </svg>
        Delete
      </button>
    </div>

    <h1 class="rd-subj">{{ email.subject || '(no subject)' }}</h1>

    <div class="rd-meta">
      <div class="rd-avatar">{{ senderInitials }}</div>
      <div class="rd-info">
        <div class="rd-sender-row">
          <span class="rd-sender">{{ senderName }}</span>
          <span class="rd-email">&lt;{{ senderEmail }}&gt;</span>
          <span class="rd-date">{{ formattedDate }}</span>
        </div>
        <div class="rd-to">To: {{ recipients }}</div>
      </div>
    </div>

    <div class="rd-body" v-html="sanitizedBodyHtml" />
  </div>
</template>

<style scoped>
.rd {
  max-width: 680px;
  margin: 0 auto;
  padding: 36px 44px 100px;
  position: relative;
  z-index: 1;
  animation: fadeIn 0.2s var(--ease);
}

.rd-bar {
  display: flex;
  gap: 5px;
  margin-bottom: 24px;
}
.rd-btn {
  height: 30px;
  padding: 0 12px;
  border: 1px solid var(--c-border);
  border-radius: 7px;
  background: var(--c-bg2);
  color: var(--c-t2);
  font-size: 12px;
  font-weight: 480;
  font-family: var(--font);
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 5px;
  transition: all 0.12s var(--ease);
  box-shadow: var(--c-card-shadow);
}
.rd-btn:hover {
  border-color: var(--c-border2);
  color: var(--c-t0);
  box-shadow: var(--c-card-shadow2);
  transform: translateY(-1px);
}
.rd-btn:active {
  transform: translateY(0) scale(0.97);
}
.rd-btn svg {
  width: 13px;
  height: 13px;
}

.rd-subj {
  font-size: 24px;
  font-weight: 680;
  color: var(--c-t0);
  line-height: 1.3;
  letter-spacing: -0.4px;
  margin-bottom: 26px;
}

.rd-meta {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  margin-bottom: 30px;
  padding-bottom: 24px;
  border-bottom: 1px solid var(--c-border);
}
.rd-avatar {
  width: 40px;
  height: 40px;
  border-radius: 50%;
  background: var(--c-gradient3);
  border: 1px solid var(--c-border);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 13px;
  font-weight: 640;
  color: var(--c-primary-text);
  flex-shrink: 0;
}
.rd-info {
  flex: 1;
  min-width: 0;
}
.rd-sender-row {
  display: flex;
  align-items: baseline;
  gap: 7px;
  margin-bottom: 2px;
  flex-wrap: wrap;
}
.rd-sender {
  font-size: 14px;
  font-weight: 560;
  color: var(--c-t0);
}
.rd-email {
  font-size: 11.5px;
  color: var(--c-t3);
}
.rd-date {
  font-size: 11.5px;
  color: var(--c-t3);
  margin-left: auto;
}
.rd-to {
  font-size: 11.5px;
  color: var(--c-t3);
}

.rd-body {
  font-size: 14.5px;
  line-height: 1.85;
  color: var(--c-t1);
  font-weight: 370;
}
.rd-body :deep(p) {
  margin-bottom: 18px;
}
.rd-body :deep(a) {
  color: var(--c-primary-text);
  text-decoration: underline;
}
.rd-body :deep(img) {
  max-width: 100%;
  height: auto;
}

.rd-loading {
  max-width: 680px;
  margin: 0 auto;
  padding: 60px 44px;
}
.rd-error {
  max-width: 680px;
  margin: 0 auto;
  padding: 60px 44px;
  color: var(--c-danger);
  font-size: 13px;
  position: relative;
  z-index: 1;
}
.skeleton-title {
  width: 60%;
  height: 28px;
  border-radius: 6px;
  background: var(--c-bg3);
  margin-bottom: 30px;
  animation: pulse 1.5s ease-in-out infinite;
}
.skeleton-meta {
  width: 100%;
  height: 50px;
  border-radius: 6px;
  background: var(--c-bg3);
  margin-bottom: 30px;
  animation: pulse 1.5s ease-in-out infinite;
}
.skeleton-body {
  width: 100%;
  height: 200px;
  border-radius: 6px;
  background: var(--c-bg3);
  animation: pulse 1.5s ease-in-out infinite;
}
@keyframes pulse {
  0%, 100% { opacity: 0.4; }
  50% { opacity: 0.7; }
}
</style>
