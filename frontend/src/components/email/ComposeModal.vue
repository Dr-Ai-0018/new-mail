<script setup lang="ts">
import { ref, watch } from 'vue'
import { useUiStore } from '@/stores/ui'
import { useAuthStore } from '@/stores/auth'
import * as emailApi from '@/api/emails'

const ui = useUiStore()
const auth = useAuthStore()

const to = ref('')
const subject = ref('')
const body = ref('')
const sending = ref(false)
const error = ref('')

const inReplyToId = ref<string | undefined>(undefined)

watch(() => ui.composeOpen, (open) => {
  if (open) {
    error.value = ''
    const prefill = ui.composePrefill
    if (prefill) {
      to.value = prefill.to ?? ''
      subject.value = prefill.subject ?? ''
      body.value = prefill.body ?? ''
      inReplyToId.value = prefill.inReplyToId
    }
  }
})

function reset() {
  to.value = ''
  subject.value = ''
  body.value = ''
  error.value = ''
  sending.value = false
  inReplyToId.value = undefined
}

function close() {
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
    await emailApi.sendEmail({
      to: recipients,
      subject: subject.value,
      text_body: body.value,
      in_reply_to_id: inReplyToId.value,
    })
    close()
    showToast('Email sent successfully')
  } catch (e: unknown) {
    const err = e as { message?: string; detail?: string }
    error.value = err.message ?? err.detail ?? 'Failed to send email'
  } finally {
    sending.value = false
  }
}

function showToast(message: string) {
  const container = document.getElementById('toast-container')
    ?? createToastContainer()

  const toast = document.createElement('div')
  toast.className = 'toast'
  toast.innerHTML = `
    <div class="toast-icon success">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round">
        <polyline points="20 6 9 17 4 12"/>
      </svg>
    </div>
    <span>${message}</span>
    <div class="toast-progress"><div class="toast-progress-bar"></div></div>
  `
  container.appendChild(toast)
  setTimeout(() => {
    toast.classList.add('hide')
    setTimeout(() => toast.remove(), 300)
  }, 3000)
}

function createToastContainer(): HTMLElement {
  const el = document.createElement('div')
  el.id = 'toast-container'
  el.className = 'toast-container'
  document.body.appendChild(el)
  return el
}
</script>

<template>
  <Teleport to="body">
    <Transition name="overlay">
      <div v-if="ui.composeOpen" class="compose-overlay" @click.self="close">
        <Transition name="modal" appear>
          <div class="compose-modal">
            <div class="compose-header">
              <span class="compose-title">New Message</span>
              <button class="compose-close" @click="close">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
                  <line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" />
                </svg>
              </button>
            </div>

            <div class="compose-field">
              <span class="compose-label">From</span>
              <span class="compose-from">{{ auth.userEmail }}</span>
            </div>

            <div class="compose-field">
              <span class="compose-label">To</span>
              <input
                v-model="to"
                class="compose-input"
                placeholder="recipient@example.com"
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

            <div class="compose-body">
              <textarea
                v-model="body"
                placeholder="Write your message..."
              />
            </div>

            <div v-if="error" class="compose-error">{{ error }}</div>

            <div class="compose-footer">
              <button
                class="compose-send"
                :disabled="sending"
                @click="handleSend"
              >
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round">
                  <line x1="22" y1="2" x2="11" y2="13" />
                  <polygon points="22 2 15 22 11 13 2 9 22 2" />
                </svg>
                {{ sending ? 'Sending...' : 'Send' }}
              </button>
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
  z-index: 250;
  display: flex;
  align-items: flex-end;
  justify-content: center;
  padding: 20px;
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
.compose-close {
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
.compose-close:hover { background: var(--c-hover); color: var(--c-t0); }
.compose-close:active { transform: scale(0.9); }
.compose-close svg { width: 16px; height: 16px; }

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

.compose-body {
  flex: 1;
  padding: 16px 18px;
  min-height: 200px;
}
.compose-body textarea {
  width: 100%;
  height: 100%;
  min-height: 180px;
  border: none;
  background: none;
  outline: none;
  resize: none;
  color: var(--c-t1);
  font-size: 14px;
  line-height: 1.7;
  font-family: var(--font);
}
.compose-body textarea::placeholder { color: var(--c-t4); }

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
</style>

<style>
/* Toast — global styles (not scoped, used by showToast) */
.toast-container {
  position: fixed;
  top: 16px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 300;
  display: flex;
  flex-direction: column;
  gap: 8px;
  align-items: center;
  pointer-events: none;
}
.toast {
  padding: 10px 18px;
  background: var(--c-bg2);
  border: 1px solid var(--c-border2);
  border-radius: 10px;
  box-shadow: var(--c-float-shadow);
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 13px;
  color: var(--c-t1);
  font-weight: 480;
  animation: toastIn 0.4s var(--spring);
  backdrop-filter: blur(12px);
  position: relative;
  pointer-events: auto;
}
.toast.hide { animation: toastOut 0.3s var(--ease) forwards; }
.toast-icon {
  width: 20px;
  height: 20px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.toast-icon.success { background: var(--c-success-soft); color: var(--c-success); }
.toast-icon.error { background: rgba(229, 72, 77, 0.08); color: var(--c-danger); }
.toast-icon svg { width: 12px; height: 12px; }
.toast-progress {
  position: absolute;
  bottom: 0;
  left: 12px;
  right: 12px;
  height: 2px;
  background: var(--c-border);
  border-radius: 1px;
  overflow: hidden;
}
.toast-progress-bar {
  height: 100%;
  background: var(--c-success);
  border-radius: 1px;
  animation: progressShrink 3s linear forwards;
}
</style>
