<script setup lang="ts">
import { computed, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import SidebarNav from './SidebarNav.vue'
import DockNav from './DockNav.vue'
import TopBar from './TopBar.vue'
import ComposeModal from '@/components/email/ComposeModal.vue'
import CommandPalette from './CommandPalette.vue'
import ShortcutsHelp from './ShortcutsHelp.vue'
import { useUiStore } from '@/stores/ui'
import { useEmailStore } from '@/stores/email'
import { useAppearancePrefs } from '@/composables/useAppearancePrefs'

const ui = useUiStore()
const emailStore = useEmailStore()
const router = useRouter()
const { toggleNavMode } = useAppearancePrefs()

/** 判断当前焦点是否在可编辑区域（输入框/文本域/contenteditable） */
function isEditing(e: KeyboardEvent): boolean {
  const t = e.target
  if (t instanceof HTMLInputElement || t instanceof HTMLTextAreaElement) return true
  if (t instanceof HTMLElement && t.isContentEditable) return true
  return false
}

/** 判断是否有弹层打开（此时只处理 Escape） */
function hasOverlay(): boolean {
  return ui.composeOpen || ui.commandPaletteOpen || ui.shortcutsHelpOpen
}

/** 获取当前操作的邮件 ID（detail > focused） */
function targetId(): string | null {
  return emailStore.activeEmailId()
}

/** 判断是否在邮箱视图 */
function inMailView(): boolean {
  return router.currentRoute.value.path.startsWith('/mail')
}

const showMailChrome = computed(() => router.currentRoute.value.path.startsWith('/mail'))

function handleKeydown(e: KeyboardEvent) {
  const meta = e.metaKey || e.ctrlKey

  // ── 全局快捷键（无论焦点在哪里都生效） ──
  if (meta && e.key === 'k') {
    e.preventDefault()
    ui.toggleCommandPalette()
    return
  }
  if (meta && e.key === 'n') {
    e.preventDefault()
    toggleNavMode()
    return
  }
  if (e.key === 'Escape') {
    if (ui.zenMode) { ui.zenMode = false; return }
    if (ui.listDrawerOpen) { ui.listDrawerOpen = false; return }
    if (ui.cardViewOpen) { ui.cardViewOpen = false; return }
    ui.closeAllOverlays()
    return
  }

  // ── 以下快捷键仅在非编辑区域、无弹层时生效 ──
  if (isEditing(e) || meta || hasOverlay()) return

  const key = e.key

  // ? → 快捷键帮助
  if (key === '?') {
    e.preventDefault()
    ui.toggleShortcutsHelp()
    return
  }

  // l → 列表抽屉
  if (key === 'l') {
    e.preventDefault()
    ui.toggleListDrawer()
    return
  }

  // c → 写信
  if (key === 'c') {
    e.preventDefault()
    ui.toggleCompose()
    return
  }

  // 以下仅限邮箱视图
  if (!inMailView()) return

  // j / ArrowDown → 下一封
  if (key === 'j' || key === 'ArrowDown') {
    e.preventDefault()
    emailStore.focusNext()
    return
  }

  // k / ArrowUp → 上一封
  if (key === 'k' || key === 'ArrowUp') {
    e.preventDefault()
    emailStore.focusPrev()
    return
  }

  // Enter / o → 打开聚焦的邮件
  if (key === 'Enter' || key === 'o') {
    e.preventDefault()
    emailStore.openFocused()
    return
  }

  // r → 回复
  if (key === 'r' && !e.shiftKey) {
    const email = emailStore.selectedEmail
    if (!email) return
    e.preventDefault()
    const from = email.from?.[0]
    const textBody = getPlainBody(email)
    const quoted = textBody.split('\n').map((l: string) => `> ${l}`).join('\n')
    ui.openComposeWith({
      to: from?.email ?? '',
      subject: `Re: ${email.subject ?? ''}`,
      body: `\n\n--- Original Message ---\n${quoted}`,
      inReplyToId: email.id,
    })
    return
  }

  // a → 全部回复（Reply All）
  if (key === 'a') {
    const email = emailStore.selectedEmail
    if (!email) return
    e.preventDefault()
    const allRecipients = [
      ...(email.from ?? []),
      ...(email.to ?? []),
      ...(email.cc ?? []),
    ].map((r) => r.email).filter(Boolean).join(', ')
    const textBody = getPlainBody(email)
    const quoted = textBody.split('\n').map((l: string) => `> ${l}`).join('\n')
    ui.openComposeWith({
      to: allRecipients,
      subject: `Re: ${email.subject ?? ''}`,
      body: `\n\n--- Original Message ---\n${quoted}`,
      inReplyToId: email.id,
    })
    return
  }

  // f → 转发
  if (key === 'f') {
    const email = emailStore.selectedEmail
    if (!email) return
    e.preventDefault()
    const senderName = email.from?.[0]?.name || email.from?.[0]?.email || 'Unknown'
    const senderEmail = email.from?.[0]?.email || ''
    const textBody = getPlainBody(email)
    ui.openComposeWith({
      to: '',
      subject: `Fwd: ${email.subject ?? ''}`,
      body: `\n\n--- Forwarded Message ---\nFrom: ${senderName} <${senderEmail}>\nSubject: ${email.subject ?? ''}\n\n${textBody}`,
    })
    return
  }

  // s → 收藏/取消收藏
  if (key === 's') {
    const id = targetId()
    if (!id) return
    e.preventDefault()
    emailStore.toggleStar(id)
    return
  }

  // u → 切换已读/未读
  if (key === 'u') {
    e.preventDefault()
    emailStore.toggleUnread()
    return
  }

  // e → 归档
  if (key === 'e') {
    const id = targetId()
    if (!id) return
    e.preventDefault()
    emailStore.archiveEmail(id)
    return
  }

  // # (Shift+3) → 删除
  if (key === '#') {
    const id = targetId()
    if (!id) return
    e.preventDefault()
    emailStore.deleteEmailById(id)
    return
  }
}

/** 从 EmailDetail 对象中提取纯文本正文 */
function getPlainBody(email: { textBody?: Array<{ partId: string }> | null; bodyValues?: Record<string, { value: string }> | null; preview?: string | null }): string {
  if (!email.bodyValues) return email.preview ?? ''
  const textParts = email.textBody
  if (textParts?.length) {
    const partId = textParts[0]?.partId
    if (partId && email.bodyValues[partId]) {
      return email.bodyValues[partId]!.value
    }
  }
  return email.preview ?? ''
}

onMounted(() => document.addEventListener('keydown', handleKeydown))
onUnmounted(() => document.removeEventListener('keydown', handleKeydown))
</script>

<template>
  <div class="app-layout" :class="{ 'list-open': ui.listDrawerOpen }">
    <SidebarNav v-if="showMailChrome" />
    <div class="app-main">
      <slot />
    </div>
    <DockNav v-if="showMailChrome" />
    <TopBar />
    <ComposeModal />
    <CommandPalette />
    <ShortcutsHelp />
  </div>
</template>

<style scoped>
.app-layout {
  display: flex;
  width: 100%;
  height: 100vh;
  overflow: hidden;
}

.app-main {
  flex: 1;
  display: flex;
  overflow: hidden;
  position: relative;
}
</style>
