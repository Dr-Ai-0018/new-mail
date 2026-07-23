<script setup lang="ts">
import { computed, nextTick, ref, watch, onUnmounted, defineAsyncComponent } from 'vue'
import DOMPurify from 'dompurify'
import { useUiStore } from '@/stores/ui'
import { useAuthStore } from '@/stores/auth'
import * as emailApi from '@/api/emails'
import * as usersApi from '@/api/users'
import { useToast } from '@/composables/useToast'
import { useUndoSend } from '@/composables/useUndoSend'
import { useFocusTrap } from '@/composables/useFocusTrap'
import type { AttachmentUpload } from '@/types'

const toast = useToast()

// 懒加载富文本编辑器：tiptap 体积大，仅在撰写弹窗打开时才加载，不进首屏 bundle
const RichTextEditor = defineAsyncComponent(() => import('./RichTextEditor.vue'))

const ui = useUiStore()
const auth = useAuthStore()

const to = ref('')
/**
 * CC(CC-only):
 * - 收起态(showCc=false)不清 model,一次 draft 生命周期内可反复隐藏/展开
 * - prefill.cc 非空时 composeOpen watch 自动展开
 * - 隐藏字段含值时 send 依然带 cc,不会因 UI 收起而偷偷丢字段
 */
const cc = ref('')
const showCc = ref(false)
const subject = ref('')
const body = ref('') // HTML 富文本内容
const sending = ref(false)
const savingDraft = ref(false)
const error = ref('')
const inReplyToId = ref<string | undefined>(undefined)
const expanded = ref(false)
const editorRef = ref<{ getText: () => string; isEmpty: () => boolean } | null>(null)

// modal focus:role/aria-modal 挂 .compose-modal,
// initialFocus = To input;Esc 由 template 上 @keydown.esc.stop.prevent 拦住,
// 不再冒泡到 AppLayout 全局 Esc handler。
const composeModalRef = ref<HTMLElement | null>(null)
const toInputRef = ref<HTMLElement | null>(null)
useFocusTrap(composeModalRef, computed(() => ui.composeOpen), {
  initialFocus: toInputRef,
})

// CC-only hardening:Cc disclosure button 保留同一个,
// 避免展开/收起时 v-if 换 button 导致焦点掉 BODY;展开时 focus 转 CC input,
// 收起时按钮依然存在,焦点自然保留。
const ccInputRef = ref<HTMLElement | null>(null)
async function toggleCc() {
  showCc.value = !showCc.value
  if (showCc.value) {
    await nextTick()
    ccInputRef.value?.focus()
  }
}

/** 纯文本（回复/转发 prefill、草稿迁移）转成最简 HTML，保留换行 */
function plainToHtml(text: string): string {
  if (!text) return ''
  if (/<[a-z][\s\S]*>/i.test(text)) return text // 已是 HTML 直接用
  const esc = text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
  return esc.replace(/\n/g, '<br>')
}

// 附件
const uploadedAttachments = ref<AttachmentUpload[]>([])
const uploading = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)
const dragOver = ref(false)

// ── 草稿自动保存 ──
const DRAFT_KEY = 'kb-compose-draft'
const draftStatus = ref<'idle' | 'saving' | 'saved'>('idle')
let draftTimer: ReturnType<typeof setInterval> | null = null
const hasDraftToRestore = ref(false)

interface DraftData {
  to: string
  /** CC(CC-only):localStorage 本地草稿,保留 CC 逗号分隔字符串 */
  cc?: string
  subject: string
  body: string
  inReplyToId?: string
  savedAt: number
}

function saveDraftToLocal() {
  const bodyHasContent = editorRef.value
    ? !editorRef.value.isEmpty()
    : !!body.value.replace(/<[^>]*>/g, '').trim()
  const hasContent =
    to.value.trim() || cc.value.trim() || subject.value.trim() || bodyHasContent
  if (!hasContent) {
    localStorage.removeItem(DRAFT_KEY)
    draftStatus.value = 'idle'
    return
  }
  draftStatus.value = 'saving'
  const draft: DraftData = {
    to: to.value,
    cc: cc.value || undefined,
    subject: subject.value,
    body: body.value,
    inReplyToId: inReplyToId.value,
    savedAt: Date.now(),
  }
  localStorage.setItem(DRAFT_KEY, JSON.stringify(draft))
  draftStatus.value = 'saved'
}

function loadDraftFromLocal(): DraftData | null {
  try {
    const raw = localStorage.getItem(DRAFT_KEY)
    if (!raw) return null
    const draft = JSON.parse(raw) as DraftData
    // 超过 7 天的草稿丢弃
    if (Date.now() - draft.savedAt > 7 * 24 * 60 * 60 * 1000) {
      localStorage.removeItem(DRAFT_KEY)
      return null
    }
    return draft
  } catch {
    return null
  }
}

function restoreDraft() {
  const draft = loadDraftFromLocal()
  if (draft) {
    to.value = draft.to
    cc.value = draft.cc ?? ''
    showCc.value = !!cc.value
    subject.value = draft.subject
    body.value = draft.body
    inReplyToId.value = draft.inReplyToId
  }
  hasDraftToRestore.value = false
}

function discardDraft() {
  localStorage.removeItem(DRAFT_KEY)
  hasDraftToRestore.value = false
}

function startDraftTimer() {
  stopDraftTimer()
  // 首次 5 秒后保存，之后每 30 秒
  draftTimer = setInterval(saveDraftToLocal, 30_000)
}

function stopDraftTimer() {
  if (draftTimer) {
    clearInterval(draftTimer)
    draftTimer = null
  }
}

onUnmounted(stopDraftTimer)

async function loadSignature(): Promise<{ enabled: boolean; html: string }> {
  try {
    const s = await usersApi.getSettings()
    return { enabled: !!s.signatureEnabled, html: s.htmlSignature || '' }
  } catch {
    return { enabled: false, html: '' }
  }
}

function applySignature(html: string) {
  if (!html || body.value.includes(html)) return
  const block = `<p></p>${html}`
  body.value = body.value ? `${block}<p></p>${body.value}` : block
}

watch(() => ui.composeOpen, async (open) => {
  if (!open) {
    stopDraftTimer()
    return
  }
  error.value = ''
  draftStatus.value = 'idle'
  let allowSignature = false
  const prefill = ui.composePrefill
  if (prefill) {
    to.value = prefill.to ?? ''
    // CC:prefill.cc 并入既有 reset,非空自动展开
    cc.value = prefill.cc ?? ''
    showCc.value = !!cc.value
    subject.value = prefill.subject ?? ''
    body.value = plainToHtml(prefill.body ?? '')
    inReplyToId.value = prefill.inReplyToId
    uploadedAttachments.value = prefill.attachments ? [...prefill.attachments] : []
    hasDraftToRestore.value = false
    allowSignature = true
  } else {
    // 没有 prefill 时检查本地草稿(CC hardening:only-cc 草稿也应触发恢复入口)
    const draft = loadDraftFromLocal()
    if (draft && (draft.to || draft.cc || draft.subject || draft.body)) {
      hasDraftToRestore.value = true
    } else {
      allowSignature = true
    }
  }
  startDraftTimer()
  // 启用签名且非"待恢复草稿"场景下，自动追加签名
  if (allowSignature) {
    const sig = await loadSignature()
    if (sig.enabled && ui.composeOpen && !hasDraftToRestore.value) {
      applySignature(sig.html)
    }
  }
})

function reset() {
  to.value = ''
  cc.value = ''
  showCc.value = false
  subject.value = ''
  body.value = ''
  error.value = ''
  sending.value = false
  inReplyToId.value = undefined
  uploadedAttachments.value = []
  uploading.value = false
  dragOver.value = false
  draftStatus.value = 'idle'
  hasDraftToRestore.value = false
  expanded.value = false
}

function close() {
  // 关闭前保存一次草稿（如果有内容）
  saveDraftToLocal()
  ui.composeOpen = false
  reset()
}

function parseRecipients(input: string): Array<{ email: string; name?: string }> {
  return input
    .split(/[,;]\s*/)
    .map((s) => s.trim())
    .filter(Boolean)
    .map((email) => ({ email }))
}

async function handleFiles(files: FileList | File[]) {
  error.value = ''
  uploading.value = true
  try {
    for (const file of Array.from(files)) {
      const result = await emailApi.uploadAttachment(file)
      uploadedAttachments.value.push(result)
    }
  } catch {
    error.value = 'Failed to upload attachment'
  } finally {
    uploading.value = false
  }
}

function onFileSelect(e: Event) {
  const input = e.target as HTMLInputElement
  if (input.files?.length) {
    handleFiles(input.files)
    input.value = ''
  }
}

function onDrop(e: DragEvent) {
  dragOver.value = false
  if (e.dataTransfer?.files?.length) {
    handleFiles(e.dataTransfer.files)
  }
}

function removeAttachment(index: number) {
  uploadedAttachments.value.splice(index, 1)
}

function formatSize(bytes: number | null | undefined): string {
  if (!bytes) return ''
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

async function saveServerDraft() {
  savingDraft.value = true
  try {
    await emailApi.saveDraft({
      to: parseRecipients(to.value),
      // CC:即使 UI 收起(showCc=false),含值时依然带 cc — 隐藏字段不偷偷丢
      cc: parseRecipients(cc.value),
      subject: subject.value,
      html_body: DOMPurify.sanitize(body.value),
      text_body: editorRef.value?.getText() ?? '',
      attachments: uploadedAttachments.value.length ? uploadedAttachments.value : undefined,
    })
    toast.success('Draft saved to Drafts')
  } catch {
    toast.error('Failed to save draft to server')
  } finally {
    savingDraft.value = false
  }
}

async function handleSend() {
  error.value = ''

  const recipients = parseRecipients(to.value)
  if (recipients.length === 0) {
    error.value = 'Please enter at least one recipient'
    return
  }

  if (!subject.value.trim()) {
    error.value = 'Please enter a subject'
    return
  }

  sending.value = true
  try {
    const htmlBody = DOMPurify.sanitize(body.value)
    const textBody = editorRef.value?.getText() ?? ''
    // 撤回时回填撰写框用的快照(发送前捕获,含附件、CC)
    // CC:snapshot 直接读 cc raw 字符串;useUndoSend 无 CC 专用逻辑,
    // 通过 ComposePrefill 承载,cancel restore 时 composeOpen watch 自动展开 CC。
    const snapshot = {
      to: to.value,
      cc: cc.value || undefined,
      subject: subject.value,
      body: body.value,
      inReplyToId: inReplyToId.value,
      attachments: uploadedAttachments.value.length ? [...uploadedAttachments.value] : undefined,
    }
    const resp = await emailApi.sendEmail({
      to: recipients,
      // CC:即使 UI 收起,含值时依然发出 cc — 不因收起而偷偷丢字段
      cc: parseRecipients(cc.value),
      subject: subject.value,
      html_body: htmlBody,
      text_body: textBody,
      in_reply_to_id: inReplyToId.value,
      attachments: uploadedAttachments.value.length
        ? uploadedAttachments.value
        : undefined,
    })
    // 先 reset 清空表单，再 close（close 会 saveDraftToLocal，空表单不会存盘）
    reset()
    localStorage.removeItem(DRAFT_KEY)
    stopDraftTimer()
    ui.composeOpen = false
    if (resp.status === 'queued' && resp.outboxId && resp.sendAt) {
      // 进入撤回窗口:底部倒计时 pill 接管反馈
      useUndoSend().track({ outboxId: resp.outboxId, sendAt: resp.sendAt, snapshot })
    } else {
      toast.success('Email sent successfully')
    }
  } catch (e: unknown) {
    const err = e as { message?: string; detail?: string }
    error.value = err.message ?? err.detail ?? 'Failed to send email'
  } finally {
    sending.value = false
  }
}

</script>

<template>
  <Teleport to="body">
    <Transition name="overlay">
      <div v-if="ui.composeOpen" class="compose-overlay" :class="{ expanded }" @click.self="close">
        <Transition name="modal" appear>
          <div
            ref="composeModalRef"
            class="compose-modal"
            :class="{ expanded }"
            role="dialog"
            aria-modal="true"
            aria-label="New Message"
            @keydown.esc.stop.prevent="close"
          >
            <div class="compose-header">
              <span class="compose-title">New Message</span>
              <div class="compose-header-actions">
                <button
                  class="compose-expand"
                  :title="expanded ? '退出全屏' : '全屏'"
                  @click="expanded = !expanded"
                >
                  <svg v-if="!expanded" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
                    <path d="M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7" />
                  </svg>
                  <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
                    <path d="M4 14h6v6M20 10h-6V4M14 10l7-7M3 21l7-7" />
                  </svg>
                </button>
                <button class="compose-close" title="关闭" @click="close">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
                    <line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" />
                  </svg>
                </button>
              </div>
            </div>

            <!-- 草稿恢复提示 -->
            <div v-if="hasDraftToRestore" class="draft-banner">
              <span>You have an unsaved draft.</span>
              <button class="draft-restore-btn" @click="restoreDraft">Restore</button>
              <button class="draft-discard-btn" @click="discardDraft">Discard</button>
            </div>

            <div class="compose-field">
              <span class="compose-label">From</span>
              <span class="compose-from">{{ auth.userEmail }}</span>
            </div>

            <div class="compose-field">
              <span class="compose-label">To</span>
              <input
                ref="toInputRef"
                v-model="to"
                class="compose-input"
                placeholder="recipient@example.com"
                @keydown.enter.prevent
              />
              <!-- CC-only(hardening):同一个 disclosure button,
                   避免 v-if 换按钮导致焦点掉 BODY;aria-expanded/aria-controls
                   遵循 disclosure pattern;收起态不清 model,值保留。 -->
              <button
                type="button"
                class="compose-cc-toggle"
                :aria-expanded="showCc"
                aria-controls="compose-cc-field"
                :title="showCc ? 'Hide Cc(值将保留)' : 'Show Cc'"
                @click="toggleCc"
              >
                {{ showCc ? 'Hide' : 'Cc' }}
              </button>
            </div>

            <div v-if="showCc" id="compose-cc-field" class="compose-field">
              <span class="compose-label">Cc</span>
              <input
                ref="ccInputRef"
                v-model="cc"
                class="compose-input"
                placeholder="cc@example.com"
                @keydown.enter.prevent
              />
            </div>

            <div class="compose-field">
              <span class="compose-label">Subj</span>
              <input
                v-model="subject"
                class="compose-input"
                placeholder="Subject"
              />
            </div>

            <div
              class="compose-body"
              :class="{ 'drag-over': dragOver }"
              @dragover.prevent="dragOver = true"
              @dragleave.prevent="dragOver = false"
              @drop.prevent="onDrop"
            >
              <RichTextEditor
                ref="editorRef"
                v-model="body"
                placeholder="Write your message..."
              />
            </div>

            <!-- 附件列表 -->
            <div v-if="uploadedAttachments.length || uploading" class="compose-attachments">
              <div
                v-for="(att, idx) in uploadedAttachments"
                :key="att.blobId"
                class="compose-att-chip"
              >
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
                  <path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48" />
                </svg>
                <span class="att-chip-name">{{ att.name }}</span>
                <span class="att-chip-size">{{ formatSize(att.size) }}</span>
                <button class="att-chip-remove" @click="removeAttachment(idx)">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round">
                    <line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" />
                  </svg>
                </button>
              </div>
              <div v-if="uploading" class="compose-att-chip uploading">
                <div class="att-spinner" />
                <span>Uploading...</span>
              </div>
            </div>

            <div v-if="error" class="compose-error">{{ error }}</div>

            <input
              ref="fileInput"
              type="file"
              multiple
              style="display: none"
              @change="onFileSelect"
            />

            <div class="compose-footer">
              <button
                class="compose-send"
                :disabled="sending || uploading"
                @click="handleSend"
              >
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round">
                  <line x1="22" y1="2" x2="11" y2="13" />
                  <polygon points="22 2 15 22 11 13 2 9 22 2" />
                </svg>
                {{ sending ? 'Sending...' : 'Send' }}
              </button>
              <button class="compose-attach" @click="fileInput?.click()">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
                  <path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48" />
                </svg>
                Attach
              </button>
              <button class="compose-attach" :disabled="savingDraft" title="保存到服务端 Drafts" @click="saveServerDraft">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
                  <path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z" /><polyline points="17 21 17 13 7 13 7 21" /><polyline points="7 3 7 8 15 8" />
                </svg>
                {{ savingDraft ? 'Saving…' : 'Save draft' }}
              </button>
              <span v-if="draftStatus === 'saved'" class="draft-indicator">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"><polyline points="20 6 9 17 4 12"/></svg>
                Draft saved
              </span>
              <span v-else-if="draftStatus === 'saving'" class="draft-indicator saving">
                Saving...
              </span>
            </div>
          </div>
        </Transition>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.compose-overlay {
  position: fixed;
  inset: 0;
  background: var(--c-overlay);
  backdrop-filter: blur(6px);
  z-index: var(--z-overlay, 200);
  display: flex;
  align-items: flex-end;
  justify-content: center;
  padding: 20px;
}
.compose-overlay.expanded {
  align-items: center;
}

.overlay-enter-active { transition: opacity 0.2s var(--ease); }
.overlay-leave-active { transition: opacity 0.15s var(--ease); }
.overlay-enter-from,
.overlay-leave-to { opacity: 0; }

.modal-enter-active { animation: composeIn 0.3s var(--spring); }
.modal-leave-active { animation: composeIn 0.2s var(--ease) reverse; }
@keyframes composeIn {
  from { opacity: 0; transform: translateY(40px) scale(0.96); }
}

.compose-modal {
  width: 600px;
  background: var(--c-bg2);
  border: 1px solid var(--c-border2);
  border-radius: 14px;
  box-shadow: var(--c-float-shadow);
  overflow: hidden;
  display: flex;
  flex-direction: column;
  max-height: 70vh;
  transition: width 0.22s var(--ease), max-height 0.22s var(--ease);
}
.compose-modal.expanded {
  width: min(1100px, 92vw);
  max-height: 90vh;
  height: 90vh;
}

.compose-header-actions {
  display: flex;
  align-items: center;
  gap: 2px;
}

.compose-header {
  padding: 14px 18px;
  border-bottom: 1px solid var(--c-border);
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.compose-title {
  font-size: 14px;
  font-weight: 580;
  color: var(--c-t0);
}
.compose-close,
.compose-expand {
  width: 28px;
  height: 28px;
  border-radius: 7px;
  border: none;
  background: transparent;
  color: var(--c-t2);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: background 0.08s, color 0.08s, transform 0.1s;
}
.compose-close:hover,
.compose-expand:hover { background: var(--c-hover); color: var(--c-t0); }
.compose-close:active,
.compose-expand:active { transform: scale(0.9); }
.compose-close svg,
.compose-expand svg { width: 16px; height: 16px; }

.compose-field {
  display: flex;
  align-items: center;
  padding: 0 18px;
  height: 40px;
  border-bottom: 1px solid var(--c-border);
}
.compose-label {
  font-size: 12.5px;
  color: var(--c-t3);
  width: 40px;
  flex-shrink: 0;
}
.compose-from {
  font-size: 13px;
  color: var(--c-t2);
}
.compose-input {
  flex: 1;
  border: none;
  background: none;
  outline: none;
  color: var(--c-t0);
  font-size: 13px;
  font-family: var(--font);
}
.compose-input::placeholder { color: var(--c-t4); }

/* CC-only hardening:Cc 展开/收起 disclosure button。
   color 用 --c-t-meta(语义:secondary text 用 meta,--c-t3 留给
   图标/装饰);暗色对比度 6.57:1,过 WCAG AA。 */
.compose-cc-toggle {
  flex-shrink: 0;
  border: none;
  background: none;
  padding: 0 var(--sp-2, 8px);
  color: var(--c-t-meta);
  font-size: 12px;
  font-family: var(--font);
  cursor: pointer;
  transition: color var(--t-fast, 0.12s);
}
.compose-cc-toggle:hover { color: var(--c-t1); }
.compose-cc-toggle:focus-visible {
  outline: 2px solid var(--c-primary);
  outline-offset: 2px;
  border-radius: var(--r-2, 6px);
}

.compose-body {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-height: 200px;
  padding: 0 18px;
  overflow: hidden;
}

.compose-error {
  margin: 0 18px 8px;
  padding: 6px 12px;
  font-size: 12px;
  color: var(--c-danger);
  background: rgba(229, 72, 77, 0.06);
  border-radius: 6px;
  border: 1px solid rgba(229, 72, 77, 0.12);
}

.compose-footer {
  padding: 12px 18px;
  border-top: 1px solid var(--c-border);
  display: flex;
  align-items: center;
  gap: 8px;
}
.compose-send {
  height: 32px;
  padding: 0 20px;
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
  transition: filter 0.12s, transform 0.1s, box-shadow 0.2s;
  box-shadow: 0 2px 8px rgba(91, 91, 214, 0.2);
}
.compose-send:hover {
  filter: brightness(1.1);
  box-shadow: 0 4px 16px rgba(91, 91, 214, 0.3);
  transform: translateY(-1px);
}
.compose-send:active { transform: translateY(0) scale(0.97); }
.compose-send:disabled { opacity: 0.6; cursor: not-allowed; transform: none; }
.compose-send svg { width: 14px; height: 14px; }

.compose-attach {
  height: 32px;
  padding: 0 14px;
  border: 1px solid var(--c-border);
  border-radius: 8px;
  background: var(--c-bg2);
  color: var(--c-t2);
  font-size: 12.5px;
  font-weight: 480;
  font-family: var(--font);
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 5px;
  transition: all 0.12s var(--ease);
}
.compose-attach:hover {
  border-color: var(--c-border2);
  color: var(--c-t0);
}
.compose-attach svg { width: 14px; height: 14px; }

/* 草稿恢复 banner */
.draft-banner {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 18px;
  background: rgba(91, 91, 214, 0.06);
  border-bottom: 1px solid rgba(91, 91, 214, 0.12);
  font-size: 12px;
  color: var(--c-t2);
}
.draft-banner span {
  flex: 1;
}
.draft-restore-btn,
.draft-discard-btn {
  height: 24px;
  padding: 0 10px;
  border-radius: 5px;
  border: none;
  font-size: 11.5px;
  font-weight: 520;
  font-family: var(--font);
  cursor: pointer;
  transition: all 0.1s;
}
.draft-restore-btn {
  background: var(--c-primary-soft);
  color: var(--c-primary-text);
}
.draft-restore-btn:hover {
  filter: brightness(1.1);
}
.draft-discard-btn {
  background: transparent;
  color: var(--c-t3);
}
.draft-discard-btn:hover {
  color: var(--c-t0);
  background: var(--c-hover);
}

/* 草稿保存状态指示器 */
.draft-indicator {
  margin-left: auto;
  font-size: 11px;
  color: var(--c-t3);
  display: flex;
  align-items: center;
  gap: 4px;
  user-select: none;
}
.draft-indicator svg {
  width: 12px;
  height: 12px;
  color: var(--c-success);
}
.draft-indicator.saving {
  opacity: 0.6;
}

.compose-body.drag-over {
  background: rgba(91, 91, 214, 0.04);
  outline: 2px dashed var(--c-primary);
  outline-offset: -2px;
  border-radius: 0;
}

.compose-attachments {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 0 18px 12px;
}
.compose-att-chip {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 5px 10px;
  background: var(--c-bg3);
  border: 1px solid var(--c-border);
  border-radius: 7px;
  font-size: 11.5px;
  color: var(--c-t1);
  max-width: 220px;
}
.compose-att-chip > svg {
  width: 13px;
  height: 13px;
  color: var(--c-t3);
  flex-shrink: 0;
}
.att-chip-name {
  font-weight: 480;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.att-chip-size {
  color: var(--c-t3);
  flex-shrink: 0;
}
.att-chip-remove {
  width: 18px;
  height: 18px;
  border: none;
  background: transparent;
  color: var(--c-t3);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 4px;
  flex-shrink: 0;
  padding: 0;
  transition: background 0.1s, color 0.1s;
}
.att-chip-remove:hover {
  background: rgba(229, 72, 77, 0.08);
  color: var(--c-danger);
}
.att-chip-remove svg { width: 12px; height: 12px; }

.compose-att-chip.uploading {
  color: var(--c-t3);
}
.att-spinner {
  width: 14px;
  height: 14px;
  border: 2px solid var(--c-border2);
  border-top-color: var(--c-primary);
  border-radius: 50%;
  animation: spin 0.6s linear infinite;
}
@keyframes spin {
  to { transform: rotate(360deg); }
}
</style>
