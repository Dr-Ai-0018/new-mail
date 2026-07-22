<script setup lang="ts">
import { computed, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import SidebarNav from './SidebarNav.vue'
import DockNav from './DockNav.vue'
import TopBar from './TopBar.vue'
import ComposeModal from '@/components/email/ComposeModal.vue'
import UndoSendToast from '@/components/email/UndoSendToast.vue'
import CommandPalette from './CommandPalette.vue'
import ShortcutsHelp from './ShortcutsHelp.vue'
import { useUiStore } from '@/stores/ui'
import { useEmailStore } from '@/stores/email'
import { useAuthStore } from '@/stores/auth'
import { useAppearancePrefs } from '@/composables/useAppearancePrefs'
import { useSettings } from '@/composables/useSettings'

const ui = useUiStore()
const emailStore = useEmailStore()
const auth = useAuthStore()
const router = useRouter()
const { toggleNavMode, toggleTheme } = useAppearancePrefs()
const { settings } = useSettings()

/** 单键快捷键总开关（settings 未加载时默认开启） */
function shortcutsOn(): boolean {
  return settings.value?.shortcutsEnabled ?? true
}

// ── G 两键序列（g → i/s/t/d/a 跳 folder，Gmail 同款） ──
let gPending = false
let gTimer: ReturnType<typeof setTimeout> | undefined

const G_TARGETS: Record<string, string> = {
  i: 'inbox',
  s: 'starred',
  t: 'sent',
  d: 'drafts',
  a: 'archive',
}

function armG() {
  gPending = true
  if (gTimer) clearTimeout(gTimer)
  gTimer = setTimeout(() => {
    gPending = false
    gTimer = undefined
  }, 1500)
}

function disarmG() {
  gPending = false
  if (gTimer) {
    clearTimeout(gTimer)
    gTimer = undefined
  }
}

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
  if (e.isComposing) return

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
  if (meta && e.key === 'd') {
    e.preventDefault()
    void toggleTheme()
    return
  }
  if (e.key === 'Escape') {
    disarmG()
    if (ui.zenMode) { ui.zenMode = false; return }
    if (ui.listDrawerOpen) { ui.closeListDrawer(); return }
    if (ui.cardViewOpen) { ui.cardViewOpen = false; return }
    ui.closeAllOverlays()
    return
  }

  // ── 以下快捷键仅在非编辑区域、无弹层时生效 ──
  if (isEditing(e) || meta || e.altKey || hasOverlay()) return

  // 单键快捷键总开关（settings.shortcutsEnabled）
  if (!shortcutsOn()) return

  const key = e.key

  // G 序列第二键：g → i/s/t/d/a 跳 folder
  if (gPending) {
    disarmG()
    const target = G_TARGETS[key.toLowerCase()]
    if (target) {
      e.preventDefault()
      router.push(`/mail/${target}`)
      return
    }
    // 非法第二键：不吞按键，继续按单键处理
  }

  // g → 进入两键序列等待
  if (key === 'g') {
    e.preventDefault()
    armG()
    return
  }

  // ? → 快捷键帮助
  if (key === '?') {
    e.preventDefault()
    ui.toggleShortcutsHelp()
    return
  }

  // / → 命令面板（搜索）
  if (key === '/') {
    e.preventDefault()
    ui.commandPaletteOpen = true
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

  // x → 选中/取消选中当前聚焦邮件（进入批量模式）
  if (key === 'x') {
    const id = emailStore.emails[emailStore.focusedIndex]?.id ?? targetId()
    if (!id) return
    e.preventDefault()
    if (!emailStore.batchMode) emailStore.toggleBatchMode()
    emailStore.toggleSelect(id)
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

  // a → 全部回复(Reply All)
  // CC-only:按 case-insensitive 排除自己 + 排除已在新 To 的地址 +
  // dedupe;修正原逻辑"把 from+to+cc 一股脑塞进 to"的 bug。
  // to = 原 from(通常一个);cc = 原 to + cc,滤掉自己和已在新 to 的地址。
  if (key === 'a') {
    const email = emailStore.selectedEmail
    if (!email) return
    e.preventDefault()
    const meLc = (auth.userEmail || '').toLowerCase()
    const fromAddrs = (email.from ?? []).map((r) => r.email).filter(Boolean)
    const toStr = fromAddrs.join(', ')
    const toLcSet = new Set(fromAddrs.map((a) => a.toLowerCase()))
    const seenLc = new Set<string>()
    const ccList: string[] = []
    for (const r of [...(email.to ?? []), ...(email.cc ?? [])]) {
      const addr = r.email
      if (!addr) continue
      const lc = addr.toLowerCase()
      if (lc === meLc) continue        // 排除自己(case-insensitive)
      if (toLcSet.has(lc)) continue    // 排除已在新 To 的地址
      if (seenLc.has(lc)) continue     // dedupe
      seenLc.add(lc)
      ccList.push(addr)
    }
    const textBody = getPlainBody(email)
    const quoted = textBody.split('\n').map((l: string) => `> ${l}`).join('\n')
    ui.openComposeWith({
      to: toStr,
      cc: ccList.join(', '),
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
onUnmounted(() => {
  document.removeEventListener('keydown', handleKeydown)
  disarmG()
})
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
    <UndoSendToast />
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
