<script setup lang="ts">
import { computed, ref, watch, defineAsyncComponent, onMounted, onUnmounted } from 'vue'
import DOMPurify from 'dompurify'
import { useEmailStore } from '@/stores/email'
import { useUiStore } from '@/stores/ui'
import { useAuthStore } from '@/stores/auth'
import { getAttachmentUrl, sendEmail } from '@/api/emails'
import { api } from '@/api/client'
import { useToast } from '@/composables/useToast'
import { senderHue } from '@/composables/useSenderColor'

const RichTextEditor = defineAsyncComponent(() => import('./RichTextEditor.vue'))

const emailStore = useEmailStore()
const ui = useUiStore()
const auth = useAuthStore()
const toast = useToast()

const profileOpen = ref(false)
const profileRef = ref<HTMLElement | null>(null)

// drawer focus:选邮件关抽屉时 ui.suppressNextDrawerRestore=true,
// useFocusTrap 会跳过 restore;此处接管焦点到 .rd-subj[tabindex=-1]。
// subjRef 每次 EmailDetail 挂载(:key=email.id)都会重新绑定,watch 首次触发 = 挂载。
const subjRef = ref<HTMLElement | null>(null)
watch(subjRef, (el) => {
  if (el && ui.suppressNextDrawerRestore) {
    el.focus()
  }
})

function toggleProfile() {
  profileOpen.value = !profileOpen.value
}

function handleClickOutsideProfile(e: MouseEvent) {
  if (profileOpen.value && profileRef.value && !profileRef.value.contains(e.target as Node)) {
    profileOpen.value = false
  }
}

onMounted(() => document.addEventListener('click', handleClickOutsideProfile))
onUnmounted(() => document.removeEventListener('click', handleClickOutsideProfile))

// DOMPurify 全局 hook —— 只注册一次，阻止外部图片 & javascript: 链接
DOMPurify.addHook('afterSanitizeAttributes', (node) => {
  if (node.tagName === 'IMG') {
    const src = node.getAttribute('src') || ''
    // 只保留 data: URI 和 cid: 引用，阻止 HTTP(S) tracking pixel
    if (src && !src.startsWith('data:') && !src.startsWith('cid:')) {
      node.setAttribute('data-blocked-src', src)
      node.removeAttribute('src')
      node.setAttribute('alt', `[External image: ${node.getAttribute('alt') || 'blocked'}]`)
      node.setAttribute('title', 'External images blocked for privacy')
    }
    // 性能：内嵌图片懒加载 + 异步解码
    node.setAttribute('loading', 'lazy')
    node.setAttribute('decoding', 'async')
  }
  if (node.tagName === 'A') {
    const href = node.getAttribute('href') || ''
    if (href.trim().toLowerCase().startsWith('javascript:')) {
      node.removeAttribute('href')
    }
  }
})

const email = computed(() => emailStore.selectedEmail)

const isStarred = computed(() => !!email.value?.keywords?.['$flagged'])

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

// 安全加固的 DOMPurify 配置（详见原注释：阻止 style/meta/svg、id/name/style、外部图片）
function sanitize(html: string): string {
  return DOMPurify.sanitize(html, {
    FORBID_TAGS: [
      'script', 'iframe', 'object', 'embed', 'form',
      'style', 'meta', 'base', 'link', 'svg', 'math',
      'noscript', 'template', 'input', 'select', 'textarea', 'button',
    ],
    FORBID_ATTR: ['id', 'name', 'style'],
    ADD_ATTR: ['target', 'rel'],
    ALLOW_DATA_ATTR: false,
  })
}

function textToHtml(text: string): string {
  return text
    .split('\n')
    .map((line) => `<p>${escapeHtml(line) || '&nbsp;'}</p>`)
    .join('')
}

// 引用历史边界：以 > 开头、或"原邮件/Original Message"分隔线、或"…写道:"/"On … wrote:"
const QUOTE_BOUNDARY = /^\s*(?:>|-{2,}\s*(?:Original Message|Forwarded Message|回复的原邮件|转发的原邮件|原始邮件|原邮件)\s*-{2,}|(?:On .+wrote:|在[\s\S]*?写道)[:：]?\s*$)/
const QUOTE_HTML_MARKER = /-{3,}\s*(?:回复的原邮件|原邮件|原始邮件|Original Message|Forwarded Message|转发的原邮件)\s*-{3,}/

function stripQuoteMarkers(line: string): string {
  return line.replace(/^\s*(?:>\s?)+/, '')
}

const rawBodyInfo = computed<{ raw: string; isHtml: boolean }>(() => {
  if (!email.value?.bodyValues) return { raw: '', isHtml: false }
  const htmlParts = email.value.htmlBody
  if (htmlParts?.length) {
    const partId = htmlParts[0]?.partId
    if (partId && email.value.bodyValues[partId]) {
      return { raw: email.value.bodyValues[partId]!.value, isHtml: true }
    }
  }
  const textParts = email.value.textBody
  if (textParts?.length) {
    const partId = textParts[0]?.partId
    if (partId && email.value.bodyValues[partId]) {
      return { raw: email.value.bodyValues[partId]!.value, isHtml: false }
    }
  }
  return { raw: '', isHtml: false }
})

function splitHtmlAtQuote(html: string): { main: string; quoted: string } {
  const match = QUOTE_HTML_MARKER.exec(html)
  if (!match || match.index == null) return { main: html, quoted: '' }
  const before = html.slice(0, match.index)
  const tagStart = before.lastIndexOf('<')
  const splitIdx = tagStart >= 0 ? tagStart : match.index
  return {
    main: html.slice(0, splitIdx).replace(/(<br\s*\/?>|\s|&nbsp;)+$/, ''),
    quoted: html.slice(splitIdx),
  }
}

// 主正文（去掉折叠的引用历史）
const sanitizedBodyHtml = computed(() => {
  const { raw, isHtml } = rawBodyInfo.value
  if (!raw) return ''
  if (isHtml) {
    const full = sanitize(raw)
    return splitHtmlAtQuote(full).main
  }
  const lines = raw.split('\n')
  const idx = lines.findIndex((l) => QUOTE_BOUNDARY.test(l))
  const mainText = (idx < 0 ? raw : lines.slice(0, idx).join('\n'))
    .replace(/\n{3,}/g, '\n\n')
    .replace(/\n+$/, '')
    .trim()
  return sanitize(textToHtml(mainText))
})

// 折叠的引用历史（HTML + 纯文本都支持）
const quotedBodyHtml = computed(() => {
  const { raw, isHtml } = rawBodyInfo.value
  if (!raw) return ''
  if (isHtml) {
    const full = sanitize(raw)
    return splitHtmlAtQuote(full).quoted
  }
  const lines = raw.split('\n')
  const idx = lines.findIndex((l) => QUOTE_BOUNDARY.test(l))
  if (idx < 0) return ''
  const quoted = lines.slice(idx).map(stripQuoteMarkers).join('\n').trim()
  if (!quoted) return ''
  return sanitize(textToHtml(quoted))
})

const quotedExpanded = ref(false)
watch(() => email.value?.id, () => { quotedExpanded.value = false })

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

// ── 内联回复 ──
const replyOpen = ref(false)
const replyHtml = ref('')
const replySending = ref(false)
const replyEditor = ref<{ getText: () => string; isEmpty: () => boolean } | null>(null)

function openInlineReply() {
  replyOpen.value = true
  replyHtml.value = ''
}

function cancelInlineReply() {
  replyOpen.value = false
  replyHtml.value = ''
}

async function sendInlineReply() {
  if (!email.value) return
  if (replyEditor.value?.isEmpty()) {
    toast.error('回复内容不能为空')
    return
  }
  const from = email.value.from?.[0]
  if (!from?.email) {
    toast.error('找不到收件人')
    return
  }
  replySending.value = true
  try {
    const quotedPlain = getPlainTextBody()
    const quotedHtml = `<p></p><blockquote>${escapeHtml(quotedPlain).replace(/\n/g, '<br>')}</blockquote>`
    const html = DOMPurify.sanitize(replyHtml.value + quotedHtml)
    const text = `${replyEditor.value?.getText() ?? ''}\n\n--- Original Message ---\n${quotedPlain}`
    await sendEmail({
      to: [{ email: from.email, name: from.name ?? undefined }],
      subject: email.value.subject?.startsWith('Re:') ? email.value.subject : `Re: ${email.value.subject ?? ''}`,
      html_body: html,
      text_body: text,
      in_reply_to_id: email.value.id,
    })
    toast.success('Reply sent')
    cancelInlineReply()
  } catch {
    toast.error('Failed to send reply')
  } finally {
    replySending.value = false
  }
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

const attachments = computed(() => {
  return email.value?.attachments?.filter((a) => a.blobId) ?? []
})

function formatSize(bytes: number | null | undefined): string {
  if (!bytes) return ''
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function downloadAttachment(blobId: string) {
  if (!email.value) return
  const url = getAttachmentUrl(email.value.id, blobId)
  api.fetchWithAuth(url.replace('/api/v1', ''), {
    method: 'GET',
  })
    .then((res) => {
      if (!res.ok) throw new Error('Download failed')
      return res.blob()
    })
    .then((blob) => {
      const att = attachments.value.find((a) => a.blobId === blobId)
      const a = document.createElement('a')
      a.href = URL.createObjectURL(blob)
      a.download = att?.name ?? 'attachment'
      document.body.appendChild(a)
      a.click()
      setTimeout(() => {
        URL.revokeObjectURL(a.href)
        a.remove()
      }, 100)
    })
    .catch(() => {
      toast.error('附件下载失败')
    })
}

function getThreadInitials(te: { from?: Array<{ name?: string | null; email?: string }> | null }): string {
  const name = te.from?.[0]?.name || te.from?.[0]?.email || '??'
  const parts = name.split(/\s+/)
  if (parts.length >= 2 && parts[0] && parts[1]) {
    return (parts[0][0]! + parts[1][0]!).toUpperCase()
  }
  return name.slice(0, 2).toUpperCase()
}

function formatThreadDate(dateStr?: string | null): string {
  if (!dateStr) return ''
  const date = new Date(dateStr)
  const now = new Date()
  const diffMs = now.getTime() - date.getTime()
  const diffDays = Math.floor(diffMs / (1000 * 60 * 60 * 24))
  if (diffDays === 0) return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  if (diffDays < 7) return date.toLocaleDateString([], { weekday: 'short', hour: '2-digit', minute: '2-digit' })
  return date.toLocaleDateString([], { month: 'short', day: 'numeric' })
}

function getFileIcon(type: string | null | undefined): string {
  if (!type) return 'file'
  if (type.startsWith('image/')) return 'image'
  if (type.includes('pdf')) return 'pdf'
  if (type.includes('zip') || type.includes('compressed') || type.includes('archive')) return 'archive'
  if (type.includes('word') || type.includes('document')) return 'doc'
  if (type.includes('sheet') || type.includes('excel')) return 'sheet'
  return 'file'
}

// ── 阅读进度条 ──
const readProgress = ref(0)
const progressHue = computed(() => senderHue(senderEmail.value))
const wrapRef = ref<HTMLElement | null>(null)

function handleScroll() {
  const el = wrapRef.value?.parentElement // .email-stage 容器
  if (!el) return
  const scrollTop = el.scrollTop
  const scrollHeight = el.scrollHeight - el.clientHeight
  readProgress.value = scrollHeight > 0 ? Math.min(1, scrollTop / scrollHeight) : 0
}

// 双击正文触发 Zen Mode
function handleBodyDblClick() {
  ui.toggleZenMode()
}

onMounted(() => {
  const el = wrapRef.value?.parentElement
  if (el) el.addEventListener('scroll', handleScroll, { passive: true })
})

onUnmounted(() => {
  const el = wrapRef.value?.parentElement
  if (el) el.removeEventListener('scroll', handleScroll)
})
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

  <div v-else-if="email" ref="wrapRef" class="rd-wrap">
    <!-- 阅读进度条 -->
    <div class="rd-progress" :style="{ '--progress': readProgress, '--hue': progressHue }" />

    <header class="rd-header">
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
      <div class="rd-header-spacer" />
      <button class="rd-btn rd-btn-icon" :class="{ 'rd-btn-starred': isStarred }" :title="isStarred ? 'Starred' : 'Star'" @click="email && emailStore.toggleStar(email.id)">
        <svg viewBox="0 0 24 24" :fill="isStarred ? 'currentColor' : 'none'" stroke="currentColor" stroke-width="2" stroke-linecap="round">
          <polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2" />
        </svg>
        <span class="rd-sr-only">{{ isStarred ? 'Starred' : 'Star' }}</span>
      </button>
      <button class="rd-btn rd-btn-icon" title="Delete" @click="emailStore.deleteSelectedEmail()">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
          <polyline points="3 6 5 6 21 6" />
          <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
        </svg>
        <span class="rd-sr-only">Delete</span>
      </button>
    </header>

    <article class="rd">
    <h1 ref="subjRef" class="rd-subj" tabindex="-1">{{ email.subject || '(no subject)' }}</h1>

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

    <!-- 附件列表 -->
    <div v-if="attachments.length" class="rd-attachments">
      <div class="rd-att-header">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
          <path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48" />
        </svg>
        <span>{{ attachments.length }} attachment{{ attachments.length > 1 ? 's' : '' }}</span>
      </div>
      <div class="rd-att-list">
        <button
          v-for="att in attachments"
          :key="att.blobId"
          class="rd-att-item"
          @click="downloadAttachment(att.blobId)"
        >
          <div class="rd-att-icon" :data-type="getFileIcon(att.type)">
            <svg v-if="getFileIcon(att.type) === 'image'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
              <rect x="3" y="3" width="18" height="18" rx="2" ry="2" /><circle cx="8.5" cy="8.5" r="1.5" /><polyline points="21 15 16 10 5 21" />
            </svg>
            <svg v-else-if="getFileIcon(att.type) === 'pdf'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
              <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" /><polyline points="14 2 14 8 20 8" />
            </svg>
            <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
              <path d="M13 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z" /><polyline points="13 2 13 9 20 9" />
            </svg>
          </div>
          <div class="rd-att-info">
            <span class="rd-att-name">{{ att.name || 'attachment' }}</span>
            <span class="rd-att-size">{{ formatSize(att.size) }}</span>
          </div>
          <svg class="rd-att-dl" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
            <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" /><polyline points="7 10 12 15 17 10" /><line x1="12" y1="15" x2="12" y2="3" />
          </svg>
        </button>
      </div>
    </div>

    <div class="rd-body" v-html="sanitizedBodyHtml" @dblclick="handleBodyDblClick" />

    <!-- 折叠的引用历史 -->
    <div v-if="quotedBodyHtml" class="rd-quote">
      <button class="rd-quote-toggle" :class="{ open: quotedExpanded }" @click="quotedExpanded = !quotedExpanded">
        <svg viewBox="0 0 24 24" fill="currentColor"><circle cx="5" cy="12" r="2" /><circle cx="12" cy="12" r="2" /><circle cx="19" cy="12" r="2" /></svg>
        <span>{{ quotedExpanded ? '隐藏引用内容' : '显示引用内容' }}</span>
      </button>
      <blockquote v-show="quotedExpanded" class="rd-quoted" v-html="quotedBodyHtml" />
    </div>

    <!-- 线程视图 -->
    <div v-if="emailStore.threadEmails.length > 1" class="rd-thread">
      <div class="rd-thread-header">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
          <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
        </svg>
        <span>{{ emailStore.threadEmails.length }} messages in this conversation</span>
      </div>
      <div
        v-for="te in emailStore.threadEmails"
        :key="te.id"
        class="rd-thread-item"
        :class="{ current: te.id === email?.id }"
        @click="te.id !== email?.id && emailStore.fetchEmailDetail(te.id)"
      >
        <div class="rd-thread-avatar">
          {{ getThreadInitials(te) }}
        </div>
        <div class="rd-thread-info">
          <div class="rd-thread-row">
            <span class="rd-thread-sender">{{ te.from?.[0]?.name || te.from?.[0]?.email || 'Unknown' }}</span>
            <span class="rd-thread-date">{{ formatThreadDate(te.receivedAt) }}</span>
          </div>
          <div class="rd-thread-preview">{{ te.preview }}</div>
        </div>
      </div>
    </div>

    <!-- 内联回复 -->
    <div class="rd-reply">
      <button v-if="!replyOpen" class="rd-reply-trigger" @click="openInlineReply">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
          <polyline points="9 17 4 12 9 7" /><path d="M20 18v-2a4 4 0 0 0-4-4H4" />
        </svg>
        Reply to {{ senderName }}…
      </button>
      <div v-else class="rd-reply-box">
        <div class="rd-reply-head">
          <span>Reply to &lt;{{ senderEmail }}&gt;</span>
          <button class="rd-reply-close" title="Discard" @click="cancelInlineReply">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
              <line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </div>
        <div class="rd-reply-editor">
          <RichTextEditor ref="replyEditor" v-model="replyHtml" placeholder="Write your reply…" />
        </div>
        <div class="rd-reply-actions">
          <button class="rd-reply-send" :disabled="replySending" @click="sendInlineReply">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round">
              <line x1="22" y1="2" x2="11" y2="13" /><polygon points="22 2 15 22 11 13 2 9 22 2" />
            </svg>
            {{ replySending ? 'Sending…' : 'Send' }}
          </button>
          <button class="rd-reply-discard" @click="cancelInlineReply">Discard</button>
        </div>
      </div>
    </div>
    </article>
  </div>
</template>

<style scoped>
.rd-wrap {
  position: relative;
  z-index: 1;
}

/* ── 阅读进度条 ── */
.rd-progress {
  position: sticky;
  top: 0;
  z-index: var(--z-panel-header, 10);
  height: 2px;
  background: transparent;
  pointer-events: none;
}
.rd-progress::after {
  content: '';
  display: block;
  height: 100%;
  width: calc(var(--progress, 0) * 100%);
  background: hsl(var(--hue, 250), 55%, 58%);
  border-radius: 0 1px 1px 0;
  transition: width 0.1s linear;
}

.rd-header {
  position: sticky;
  top: 0;
  z-index: var(--z-panel-header, 10);
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 8px var(--content-pad-x, 48px);
  background: color-mix(in srgb, var(--c-bg2) 82%, transparent);
  backdrop-filter: blur(14px);
  border-bottom: 1px solid var(--c-border);
}
.rd-header-spacer { flex: 1; }

/* 阅读区 measure(S18 决策①路线 C 自适应):
   标准视口沉浸居中(narrow 720),超宽视口自动切宽栏(wide 960),
   相对整屏视口居中而非面板剩余空间(舞台已全屏,margin auto 天然对齐视口) */
.rd {
  max-width: var(--measure-narrow, 720px);
  margin: 0 auto;
  padding: var(--sp-8) var(--sp-10) var(--sp-20);
  animation: fadeIn 0.2s var(--ease);
}
@media (min-width: 1680px) {
  .rd {
    max-width: var(--measure-wide, 960px);
  }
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
/* 键盘 focus 可视化(Tab 到 Reply/Forward/Star/Delete 时) */
.rd-btn:focus-visible {
  outline: 2px solid var(--c-primary);
  outline-offset: 2px;
}
/* disabled:不承担 hover/active 误导反馈,cursor 明确 not-allowed */
.rd-btn:disabled,
.rd-btn:disabled:hover,
.rd-btn:disabled:active {
  opacity: 0.5;
  cursor: not-allowed;
  transform: none;
  border-color: var(--c-border);
  color: var(--c-t2);
  box-shadow: var(--c-card-shadow);
}
.rd-btn svg {
  width: 13px;
  height: 13px;
}
.rd-sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}
.rd-btn-starred {
  color: #f59e0b;
  border-color: rgba(245, 158, 11, 0.3);
}
.rd-btn-starred:hover {
  color: #d97706;
}

.rd-header-sep {
  width: 1px;
  height: 20px;
  background: var(--c-border2);
  /* margin 6→8 token 化(--sp-2)。阅读区按钮组之间的
     分隔比 dock/sidebar 的 chrome 分隔更宽,取 --sp-2 与视觉一致。 */
  margin: 0 var(--sp-2, 8px);
}
.rd-sys-btn {
  width: 30px;
  height: 30px;
  border-radius: 7px;
  border: 1px solid var(--c-border);
  background: var(--c-bg2);
  color: var(--c-t3);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: border-color 0.12s, color 0.12s;
}
.rd-sys-btn:hover {
  border-color: var(--c-border2);
  color: var(--c-t0);
}
.rd-sys-btn svg {
  width: 14px;
  height: 14px;
}
.rd-profile-wrap {
  position: relative;
}
.rd-avatar-btn {
  width: 30px;
  height: 30px;
  border-radius: var(--r-round, 999px);
  border: 1.5px solid var(--c-border2);
  background: var(--c-gradient3);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 11px;
  font-weight: 600;
  color: var(--c-primary-text);
  transition: border-color var(--t-fast, 0.12s);
  user-select: none;
}
.rd-avatar-btn:hover {
  border-color: var(--c-primary);
}
.rd-profile-drop {
  position: absolute;
  top: calc(100% + 6px);
  right: 0;
  width: 200px;
  background: var(--c-bg2);
  border: 1px solid var(--c-border2);
  border-radius: 10px;
  box-shadow: var(--c-float-shadow);
  padding: 6px;
  z-index: 60;
}
.rd-profile-header {
  padding: 8px 10px;
  border-bottom: 1px solid var(--c-border);
  margin-bottom: 4px;
}
.rd-profile-name {
  font-size: 12.5px;
  font-weight: 560;
  color: var(--c-t0);
}
.rd-profile-email {
  font-size: 11px;
  color: var(--c-t3);
  margin-top: 1px;
}
.rd-profile-item {
  padding: 7px 10px;
  border-radius: 6px;
  cursor: pointer;
  font-size: 12px;
  color: var(--c-t1);
  transition: background 0.08s;
}
.rd-profile-item:hover {
  background: var(--c-hover);
}
.rd-profile-danger {
  color: var(--c-danger);
}

/* 阅读区骨架:标题/meta/正文全部走 基础间距 token
   subj 撑版心宽,meta 分隔线保持,正文自身收 68ch 防超宽屏一行过长 */
.rd-subj {
  font-size: 24px;
  font-weight: 680;
  color: var(--c-t0);
  line-height: 1.3;
  letter-spacing: -0.4px;
  margin-bottom: var(--sp-6, 24px);
}
/* drawer focus:subj 是 tabindex="-1" 的 script focus 目标(选邮件关
   抽屉后接管焦点);不在 Tab 序里,也不需 focus 视觉环。 */
.rd-subj:focus { outline: none; }
.rd-subj:focus-visible { outline: none; }

.rd-meta {
  display: flex;
  align-items: flex-start;
  gap: var(--sp-3, 12px);
  margin-bottom: var(--sp-8, 32px);
  padding-bottom: var(--sp-6, 24px);
  border-bottom: 1px solid var(--c-border);
}
.rd-avatar {
  width: 40px;
  height: 40px;
  border-radius: var(--r-round, 999px);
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
  color: var(--c-t-meta);
}
.rd-date {
  font-size: 11.5px;
  color: var(--c-t-meta);
  margin-left: auto;
}
.rd-to {
  font-size: 11.5px;
  color: var(--c-t-meta);
}

/* 正文行宽收敛到 68ch(P1-3 阅读 measure),防止在宽栏档超宽视口上一行过长;
   仍在版心内左对齐,右侧留白由 max-width 自动产生 */
.rd-body {
  max-width: var(--measure-text, 68ch);
  font-size: 14.5px;
  line-height: 1.85;
  color: var(--c-t1);
  font-weight: 370;
}
.rd-body :deep(p) {
  margin-bottom: var(--sp-4, 16px);
}
.rd-body :deep(a) {
  color: var(--c-primary-text);
  text-decoration: underline;
}
.rd-body :deep(img) {
  max-width: 100%;
  height: auto;
}

/* 附件区域 */
/* 附件卡 token 收敛。
   仅动 spacing/radius/transition/secondary-text 色;不动 hover/active
   transform、hover box-shadow、data-type 品牌色、max-width、下载行为。 */
.rd-attachments {
  margin-bottom: var(--sp-6, 24px);
  padding: var(--sp-3, 12px) var(--sp-4, 16px);
  background: var(--c-bg3);
  border: 1px solid var(--c-border);
  border-radius: var(--r-4, 10px);
}
.rd-att-header {
  display: flex;
  align-items: center;
  gap: var(--sp-2, 8px);
  font-size: 12px;
  font-weight: 520;
  color: var(--c-t2);
  margin-bottom: var(--sp-3, 12px);
}
.rd-att-header svg {
  width: 14px;
  height: 14px;
}
.rd-att-list {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sp-2, 8px);
}
.rd-att-item {
  display: flex;
  align-items: center;
  gap: var(--sp-3, 12px);
  padding: var(--sp-2, 8px) var(--sp-3, 12px);
  background: var(--c-bg2);
  border: 1px solid var(--c-border);
  border-radius: var(--r-3, 8px);
  cursor: pointer;
  font-family: var(--font);
  transition:
    border-color var(--t-fast, 0.12s),
    box-shadow var(--t-fast, 0.12s),
    transform var(--t-fast, 0.12s);
  max-width: 260px;
}
.rd-att-item:hover {
  border-color: var(--c-primary);
  box-shadow: 0 2px 8px rgba(91, 91, 214, 0.1);
  transform: translateY(-1px);
}
.rd-att-item:active {
  transform: translateY(0) scale(0.98);
}
.rd-att-icon {
  width: 32px;
  height: 32px;
  border-radius: var(--r-3, 8px);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  background: var(--c-bg3);
}
.rd-att-icon svg {
  width: 16px;
  height: 16px;
  color: var(--c-t2);
}
.rd-att-icon[data-type='image'] { background: rgba(59, 130, 246, 0.08); }
.rd-att-icon[data-type='image'] svg { color: #3b82f6; }
.rd-att-icon[data-type='pdf'] { background: rgba(239, 68, 68, 0.08); }
.rd-att-icon[data-type='pdf'] svg { color: #ef4444; }
.rd-att-info {
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.rd-att-name {
  font-size: 12.5px;
  font-weight: 480;
  color: var(--c-t0);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.rd-att-size {
  font-size: 11px;
  color: var(--c-t-meta);
}
.rd-att-dl {
  width: 14px;
  height: 14px;
  color: var(--c-t3);
  flex-shrink: 0;
  margin-left: auto;
}
.rd-att-item:hover .rd-att-dl {
  color: var(--c-primary-text);
}

/* ── 线程视图 ── */
.rd-thread {
  margin-top: 32px;
  padding-top: 24px;
  border-top: 1px solid var(--c-border);
}
.rd-thread-header {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 12px;
  font-weight: 520;
  color: var(--c-t2);
  margin-bottom: 14px;
}
.rd-thread-header svg {
  width: 15px;
  height: 15px;
}
.rd-thread-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border-radius: 9px;
  cursor: pointer;
  transition: background 0.1s;
  margin-bottom: 2px;
}
.rd-thread-item:hover {
  background: var(--c-hover);
}
.rd-thread-item.current {
  background: var(--c-active);
  cursor: default;
}
.rd-thread-item.current::after {
  content: '';
  position: absolute;
  left: 0;
  width: 3px;
  height: 20px;
  border-radius: 0 2px 2px 0;
  background: var(--c-primary);
}
.rd-thread-avatar {
  width: 30px;
  height: 30px;
  border-radius: var(--r-round, 999px);
  background: var(--c-gradient3);
  border: 1px solid var(--c-border);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 10px;
  font-weight: 640;
  color: var(--c-primary-text);
  flex-shrink: 0;
}
.rd-thread-info {
  flex: 1;
  min-width: 0;
}
.rd-thread-row {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin-bottom: 1px;
}
.rd-thread-sender {
  font-size: 12.5px;
  font-weight: 520;
  color: var(--c-t0);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.rd-thread-date {
  font-size: 10.5px;
  color: var(--c-t-meta);
  margin-left: auto;
  flex-shrink: 0;
}
.rd-thread-preview {
  font-size: 11.5px;
  color: var(--c-t-meta);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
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

/* ── 引用折叠 ── */
.rd-quote {
  margin-top: var(--sp-2, 8px);
}
.rd-quote-toggle {
  display: inline-flex;
  align-items: center;
  gap: var(--sp-2, 8px);
  height: 26px;
  padding: 0 var(--sp-3, 12px);
  border: 1px solid var(--c-border);
  border-radius: var(--r-round, 999px);
  background: var(--c-bg2);
  color: var(--c-t-meta);
  font-size: 11.5px;
  font-family: var(--font);
  cursor: pointer;
  transition:
    background var(--t-fast, 0.12s),
    color var(--t-fast, 0.12s),
    border-color var(--t-fast, 0.12s);
}
/* hover / open 上升到 --c-t1 保持状态层级明显,不迁 --c-t-meta */
.rd-quote-toggle:hover { background: var(--c-hover); color: var(--c-t1); border-color: var(--c-border2); }
.rd-quote-toggle svg { width: 15px; height: 15px; }
.rd-quote-toggle.open { color: var(--c-t1); }
.rd-quoted {
  margin: var(--sp-3, 12px) 0 0;
  padding: var(--sp-1, 4px) 0 var(--sp-1, 4px) var(--sp-4, 16px);
  border-left: 2px solid var(--c-border2);
  color: var(--c-t-meta);
  font-size: 13px;
}
/* Compact quoted typography exception:段间 2px 是引用块内的紧凑节奏,
   刻意脱离 --sp-1 (4px) 模数——若迁到 4px,引用多段会分离过大,失去
   "一整段引用"的视觉一体感。保留原值,不算遗漏。 */
.rd-quoted :deep(p) { margin: 0 0 2px; }

/* ── 内联回复 ── */
.rd-reply {
  margin-top: 20px;
  padding-top: 16px;
  border-top: 1px solid var(--c-border);
}
.rd-reply-trigger {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 11px 14px;
  border: 1px solid var(--c-border);
  border-radius: 10px;
  background: var(--c-bg2);
  color: var(--c-t3);
  font-size: 13px;
  font-family: var(--font);
  cursor: text;
  text-align: left;
  transition: border-color 0.12s, color 0.12s;
}
.rd-reply-trigger:hover { border-color: var(--c-border2); color: var(--c-t2); }
.rd-reply-trigger svg { width: 15px; height: 15px; flex-shrink: 0; }

.rd-reply-box {
  border: 1px solid var(--c-border2);
  border-radius: 10px;
  background: var(--c-bg2);
  overflow: hidden;
}
.rd-reply-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 12px;
  border-bottom: 1px solid var(--c-border);
  font-size: 12px;
  color: var(--c-t2);
}
.rd-reply-close {
  width: 24px;
  height: 24px;
  border: none;
  background: transparent;
  color: var(--c-t3);
  cursor: pointer;
  border-radius: 6px;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: background 0.08s, color 0.08s;
}
.rd-reply-close:hover { background: var(--c-hover); color: var(--c-t0); }
.rd-reply-close svg { width: 14px; height: 14px; }
.rd-reply-editor {
  padding: 0 12px;
  max-height: 320px;
  overflow-y: auto;
}
.rd-reply-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  border-top: 1px solid var(--c-border);
}
.rd-reply-send {
  height: 32px;
  padding: 0 18px;
  border: none;
  border-radius: 8px;
  background: var(--c-gradient2);
  color: #fff;
  font-size: 12.5px;
  font-weight: 550;
  font-family: var(--font);
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 6px;
  transition: filter 0.12s, transform 0.1s;
}
.rd-reply-send:hover { filter: brightness(1.1); }
.rd-reply-send:active { transform: scale(0.97); }
.rd-reply-send:disabled { opacity: 0.6; cursor: not-allowed; }
.rd-reply-send svg { width: 14px; height: 14px; }
.rd-reply-discard {
  height: 32px;
  padding: 0 14px;
  border: 1px solid var(--c-border);
  border-radius: 8px;
  background: transparent;
  color: var(--c-t2);
  font-size: 12.5px;
  font-family: var(--font);
  cursor: pointer;
  transition: color 0.12s, border-color 0.12s;
}
.rd-reply-discard:hover { color: var(--c-t0); border-color: var(--c-border2); }
</style>
