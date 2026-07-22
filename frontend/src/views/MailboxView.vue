<script setup lang="ts">
import { onMounted, onUnmounted, watch, computed, ref, nextTick } from 'vue'
import { useRoute } from 'vue-router'
import { useEmailStore, type FilterKey } from '@/stores/email'
import { useUiStore } from '@/stores/ui'
import EmailList from '@/components/email/EmailList.vue'
import EmailDetail from '@/components/email/EmailDetail.vue'
import CardView from '@/components/email/CardView.vue'
import { senderColor, senderColorSoft, senderHue } from '@/composables/useSenderColor'
import { registerScrollContainer } from '@/composables/useDockScroll'
import { prefersReducedMotion } from '@/composables/useReducedMotion'
import { useFocusTrap } from '@/composables/useFocusTrap'

const route = useRoute()
const emailStore = useEmailStore()
const ui = useUiStore()

// drawer focus:抽屉 focus trap。
// - initialFocus = .ld-close(唯一 button;.ld-search 是 palette 触发 div,不可 focus)
// - disabled 当 focusIntent === 'hover' 时:hover 打开抽屉不抢焦点,允许鼠标继续用其他 UI
// - 选邮件关抽屉时 store 已置 suppressNextDrawerRestore,useFocusTrap 走 pop-with-suppress
//   路径不 restore,焦点交给 EmailDetail onMounted 到 .rd-subj[tabindex=-1]
const drawerRef = ref<HTMLElement | null>(null)
const ldCloseRef = ref<HTMLElement | null>(null)
const drawerFocusDisabled = computed(() => ui.listDrawerFocusIntent === 'hover')
useFocusTrap(
  drawerRef,
  computed(() => ui.listDrawerOpen),
  {
    initialFocus: ldCloseRef,
    disabled: drawerFocusDisabled,
    suppressRestore: computed(() => ui.suppressNextDrawerRestore),
    // drawer focus hardening:unmount 消费 suppress flag 后清,不再依赖下次 open 清理。
    onSuppressConsumed: () => { ui.consumeSuppressDrawerRestore() },
  },
)

const folderRoleMap: Record<string, string> = {
  inbox: 'inbox', sent: 'sent', drafts: 'drafts',
  trash: 'trash', junk: 'junk', archive: 'archive',
}

const currentFolder = computed(() => (route.params['folder'] as string) || 'inbox')
const folderTitle = computed(() => {
  if (emailStore.isStarredView) return 'Starred'
  const f = currentFolder.value
  return f.charAt(0).toUpperCase() + f.slice(1)
})
const unreadCount = computed(() => {
  if (emailStore.isStarredView) return 0
  return emailStore.currentMailbox?.unreadEmails ?? 0
})

const filters: { key: FilterKey; label: string }[] = [
  { key: 'all', label: 'All' },
  { key: 'unread', label: 'Unread' },
  { key: 'flagged', label: 'Flagged' },
  { key: 'attachments', label: 'Has files' },
]

function setFilter(key: FilterKey) { emailStore.setFilter(key) }

async function loadFolder(folder: string) {
  if (folder === 'starred') {
    await emailStore.selectStarred()
    return
  }
  const role = folderRoleMap[folder] ?? folder
  const mb = emailStore.mailboxByRole(role)
  if (mb) await emailStore.selectMailbox(mb.id)
}

onMounted(async () => {
  if (emailStore.mailboxes.length === 0) {
    try { await emailStore.fetchMailboxes() } catch {}
  }
  try { await loadFolder(currentFolder.value) } catch {}
})

// ── Dock 滚动源注册(S18 F1):
//    Dock 只监听主阅读舞台的滚动,不再全局捕获;
//    Sidebar/list-drawer/命令面板等的滚动因此不会污染 Dock 状态。
const emailStageRef = ref<HTMLElement | null>(null)
let unregisterDockScroll: (() => void) | null = null

onMounted(() => {
  if (emailStageRef.value) {
    unregisterDockScroll = registerScrollContainer(emailStageRef.value)
  }
})

onUnmounted(() => {
  unregisterDockScroll?.()
  unregisterDockScroll = null
})

watch(currentFolder, (folder) => { loadFolder(folder).catch(() => undefined) })

// ── 舞台逻辑 ──

// 选中邮件后自动关闭列表抽屉
// drawer focus:抽屉打开状态下选邮件,通过 suppressRestore=true 告诉
// useFocusTrap 不 restore 到抽屉外的 caller;焦点由 EmailDetail onMounted 接管
// 到 .rd-subj[tabindex=-1]。
watch(() => emailStore.selectedEmail, (email) => {
  if (email) {
    if (ui.listDrawerOpen) {
      ui.closeListDrawer({ suppressRestore: true })
    }
    const from = email.from?.[0]
    ui.openTab({
      id: email.id,
      subject: email.subject || '(no subject)',
      senderName: from?.name || from?.email || 'Unknown',
      senderEmail: from?.email || '',
    })
  }
})

// 当前发件人的色彩（用于环境光背景）
const currentSenderEmail = computed(() => emailStore.selectedEmail?.from?.[0]?.email || '')

// ── 每个 folder 的主题 ──
// hue 驱动环境光；accent 用于气泡边框光晕、未读脉冲；effect 切换浮动动画变体
type FolderEffect = 'float' | 'drift' | 'shimmer' | 'static' | 'dim' | 'dashed'
interface FolderTheme { hue: number; sat: number; light: number; effect: FolderEffect }
const FOLDER_THEMES: Record<string, FolderTheme> = {
  inbox:   { hue: 265, sat: 55, light: 60, effect: 'float' },
  sent:    { hue: 195, sat: 60, light: 50, effect: 'drift' },
  starred: { hue: 42,  sat: 90, light: 55, effect: 'shimmer' },
  drafts:  { hue: 220, sat: 12, light: 55, effect: 'dashed' },
  archive: { hue: 210, sat: 28, light: 55, effect: 'static' },
  trash:   { hue: 5,   sat: 30, light: 55, effect: 'dim' },
  junk:    { hue: 20,  sat: 30, light: 55, effect: 'dim' },
}
const folderTheme = computed<FolderTheme & { key: string }>(() => {
  const key = emailStore.isStarredView ? 'starred' : currentFolder.value
  return { key, ...(FOLDER_THEMES[key] ?? FOLDER_THEMES['inbox']!) }
})
const folderAccent = computed(() =>
  `hsl(${folderTheme.value.hue}, ${folderTheme.value.sat}%, ${folderTheme.value.light}%)`
)
const folderGlow = computed(() =>
  `hsla(${folderTheme.value.hue}, ${folderTheme.value.sat}%, ${folderTheme.value.light}%, 0.22)`
)

const ambientHue = computed(() =>
  currentSenderEmail.value ? senderHue(currentSenderEmail.value) : folderTheme.value.hue
)

// 切换标签页时加载对应邮件；所有标签关闭时回到气泡
watch(() => ui.activeTabId, (tabId) => {
  if (tabId && tabId !== emailStore.selectedEmail?.id) {
    emailStore.fetchEmailDetail(tabId)
  }
  if (!tabId) {
    emailStore.selectedEmail = null
  }
})

// ── 气泡空态 ──
const bubbleEmails = computed(() => emailStore.emails.slice(0, 8))

// 黄金角螺旋布局 — 优美的散点分布，防止重叠
const GOLDEN_ANGLE = 137.508 * (Math.PI / 180) // ≈ 2.399 rad
function getBubbleStyle(index: number, total: number) {
  const angle = index * GOLDEN_ANGLE
  // 螺旋半径：从中心向外扩展，seed 小偏移避免完美对称
  const r = 18 + Math.sqrt(index / total) * 25
  const x = 50 + Math.cos(angle) * r
  const y = 50 + Math.sin(angle) * r
  // 每个气泡的动画参数独立
  const delay = index * 0.35
  const duration = 5 + (index % 4) * 1.2
  return {
    left: `${Math.max(8, Math.min(88, x))}%`,
    top: `${Math.max(10, Math.min(82, y))}%`,
    animationDelay: `${delay}s`,
    animationDuration: `${duration}s`,
  }
}

function getBubbleInitials(email: { from?: Array<{ name?: string | null; email?: string }> | null }) {
  const name = email.from?.[0]?.name || email.from?.[0]?.email || '??'
  const parts = name.split(/\s+/)
  if (parts.length >= 2 && parts[0] && parts[1]) return (parts[0][0]! + parts[1][0]!).toUpperCase()
  return name.slice(0, 2).toUpperCase()
}

function getBubbleColor(email: { from?: Array<{ name?: string | null; email?: string }> | null }) {
  return senderColor(email.from?.[0]?.email || '', 60, 55)
}

function getBubbleColorSoft(email: { from?: Array<{ name?: string | null; email?: string }> | null }) {
  return senderColorSoft(email.from?.[0]?.email || '', 0.1)
}

// ── FLIP Morph 过渡 ──
const morphing = ref(false)
const morphRect = ref<{ x: number; y: number; w: number; h: number } | null>(null)
const morphColor = ref('')
const morphReverse = ref(false) // 反向收缩动画

// 随机加载提示语
const loadingQuips = [
  'Fetching your mail from the cloud ☁️',
  'Almost there, hang tight…',
  'Summoning the email spirits…',
  'Warming up the inbox…',
  'Loading pixels, one by one…',
  'Decrypting mysteries…',
  'Asking the server nicely…',
  'Good things come to those who wait…',
]
const loadingQuip = ref(loadingQuips[0]!)

function openBubbleEmail(emailId: string, el?: HTMLElement) {
  // 随机选一句
  loadingQuip.value = loadingQuips[Math.floor(Math.random() * loadingQuips.length)]!
  const reduce = prefersReducedMotion()
  if (el && !reduce) {
    const rect = el.getBoundingClientRect()
    const email = emailStore.emails.find(e => e.id === emailId)
    morphColor.value = getBubbleColor(email || {})
    morphRect.value = { x: rect.left, y: rect.top, w: rect.width, h: rect.height }
    morphing.value = true
    // morph 动画播完后请求邮件，但 morphing 保持 true 直到邮件加载完
    setTimeout(() => {
      morphRect.value = null  // 只关掉 overlay，morphing 留着显示加载态
      emailStore.fetchEmailDetail(emailId)
    }, 350)
  } else {
    // reduced-motion 或没有源元素:跳过 350ms morph 等待,不设 morphRect
    // (避免 .morph-overlay 短暂闪现 + 挡住 loading-stage),
    // 仅置 morphing=true 让 loading-stage 立即显示,同时同步 fetch。
    morphRect.value = null
    morphing.value = true
    emailStore.fetchEmailDetail(emailId)
  }
  const email = emailStore.emails.find(e => e.id === emailId)
  if (email && !email.keywords?.['$seen']) {
    emailStore.markEmailRead(emailId)
  }
}

// 邮件加载完成后关闭 morphing
watch(() => emailStore.selectedEmail, (val) => {
  if (val && morphing.value) {
    morphing.value = false
  }
})

// 供 __tests__ 访问 openBubbleEmail;运行时不使用。
defineExpose({ openBubbleEmail })

// 关闭邮件时反向 morph（收缩回气泡）
function handleCloseToStage() {
  // reduced-motion 下不执行收缩动画,直接放弃 morphReverse。
  if (prefersReducedMotion()) {
    morphReverse.value = false
    return
  }
  morphReverse.value = true
  setTimeout(() => {
    morphReverse.value = false
  }, 380)
}

// watch 所有 tab 关闭 → 触发反向动画
watch(() => ui.activeTabId, (newVal, oldVal) => {
  if (!newVal && oldVal) {
    handleCloseToStage()
  }
})

// ── Quick Peek (hover 预览) ──
const peekEmailId = ref<string | null>(null)
const peekPos = ref({ x: 0, y: 0 })
let peekTimer: ReturnType<typeof setTimeout> | null = null

function onBubbleMouseEnter(e: MouseEvent, emailId: string) {
  const el = e.currentTarget as HTMLElement
  peekTimer = setTimeout(() => {
    const rect = el.getBoundingClientRect()
    const peekW = 260
    // 如果气泡偏右，预览卡放左边；否则放右边
    const rightSpace = window.innerWidth - rect.right
    const x = rightSpace > peekW + 20 ? rect.right + 12 : rect.left - peekW - 12
    // 垂直方向也限制不超出
    const y = Math.min(rect.top, window.innerHeight - 200)
    peekPos.value = { x: Math.max(8, x), y: Math.max(8, y) }
    peekEmailId.value = emailId
  }, 500)
}

function onBubbleMouseLeave() {
  if (peekTimer) { clearTimeout(peekTimer); peekTimer = null }
  peekEmailId.value = null
}

const peekEmail = computed(() => {
  if (!peekEmailId.value) return null
  return emailStore.emails.find(e => e.id === peekEmailId.value) ?? null
})

// ── 鼠标视差 ──
const mx = ref(0)
const my = ref(0)
function handleStageMouseMove(e: MouseEvent) {
  const rect = (e.currentTarget as HTMLElement).getBoundingClientRect()
  mx.value = ((e.clientX - rect.left) / rect.width - 0.5) * 2
  my.value = ((e.clientY - rect.top) / rect.height - 0.5) * 2
}

// ── 气泡拖拽（直接 DOM 操作，不走响应式，丝滑 60fps）──
let _dragEl: HTMLElement | null = null
let _dragId = ''
let _dragStartX = 0
let _dragStartY = 0
let _dragCurDx = 0
let _dragCurDy = 0
let _dragMoved = false
// 持久偏移量（非响应式，不触发重渲染）
const _offsets: Record<string, { dx: number; dy: number }> = {}

const isDragging = ref(false)

function onBubblePointerDown(e: PointerEvent, emailId: string) {
  const el = e.currentTarget as HTMLElement
  el.setPointerCapture(e.pointerId)
  _dragEl = el
  _dragId = emailId
  // 先暂停动画、清 transform，再算起点
  el.classList.add('dragging')
  el.style.animation = 'none'
  const prev = _offsets[emailId] || { dx: 0, dy: 0 }
  el.style.transform = `translate(${prev.dx}px, ${prev.dy}px)`
  _dragStartX = e.clientX - prev.dx
  _dragStartY = e.clientY - prev.dy
  _dragCurDx = prev.dx
  _dragCurDy = prev.dy
  _dragMoved = false
  isDragging.value = true
  // 关闭 Quick Peek
  if (peekTimer) { clearTimeout(peekTimer); peekTimer = null }
  peekEmailId.value = null
  e.preventDefault()
}

function onBubblePointerMove(e: PointerEvent) {
  if (!_dragEl) return
  _dragCurDx = e.clientX - _dragStartX
  _dragCurDy = e.clientY - _dragStartY
  // 直接写 DOM，0 延迟
  _dragEl.style.transform = `translate(${_dragCurDx}px, ${_dragCurDy}px)`
  _dragMoved = true
}

function onBubblePointerUp(e: PointerEvent) {
  if (!_dragEl) return
  const el = _dragEl
  const id = _dragId
  const dist = Math.sqrt(_dragCurDx * _dragCurDx + _dragCurDy * _dragCurDy)
  el.classList.remove('dragging')

  if (dist < 5 || !_dragMoved) {
    // 点击 → 重置位置，恢复动画，打开邮件
    el.style.transform = ''
    el.style.animation = ''
    delete _offsets[id]
    _dragEl = null
    isDragging.value = false
    openBubbleEmail(id, el)
  } else {
    // 拖拽完成 → 记住偏移，保持停在拖拽位置（不恢复浮动动画以免跳动）
    _offsets[id] = { dx: _dragCurDx, dy: _dragCurDy }
    _dragEl = null
    isDragging.value = false
  }
}

// ── 3D 卡片视图 (Ctrl+Tab) ──
function handleKeydownStage(e: KeyboardEvent) {
  // ` (反引号) 触发 3D 卡片视图
  if (e.key === '`' && !e.ctrlKey && !e.metaKey && !e.altKey && ui.openTabs.length > 1) {
    const t = e.target
    if (t instanceof HTMLInputElement || t instanceof HTMLTextAreaElement || (t instanceof HTMLElement && t.isContentEditable)) return
    e.preventDefault()
    ui.cardViewOpen = true
  }
}

onMounted(() => document.addEventListener('keydown', handleKeydownStage))
onUnmounted(() => document.removeEventListener('keydown', handleKeydownStage))

function onCardSelect(tabId: string) {
  ui.switchTab(tabId)
  ui.cardViewOpen = false
}
</script>

<template>
  <div
    class="stage"
    :class="{ 'zen-active': ui.zenMode }"
    :style="{ '--ambient-hue': ambientHue, '--mx': mx, '--my': my }"
    @mousemove="handleStageMouseMove"
  >
    <!-- 环境光背景 -->
    <div class="stage-ambient" />

    <!-- 左边缘触发区 + 引导图标 -->
    <div class="list-trigger" @mouseenter="ui.openListDrawer('hover')">
      <div v-if="!ui.listDrawerOpen" class="trigger-hint">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
          <polyline points="9 18 15 12 9 6" />
        </svg>
      </div>
    </div>

    <!-- 浮动列表抽屉 -->
    <Transition name="drawer">
      <div v-if="ui.listDrawerOpen" ref="drawerRef" class="list-drawer" :class="{ 'dock-mode': ui.navMode === 'dock' }">
        <div class="ld-head">
          <div class="ld-title-row">
            <h2 class="ld-title">{{ folderTitle }}</h2>
            <span v-if="unreadCount" class="ld-badge">{{ unreadCount }}</span>
            <button ref="ldCloseRef" class="ld-close" @click="ui.closeListDrawer()" title="Close">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
                <line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" />
              </svg>
            </button>
          </div>
          <div class="ld-filters">
            <button v-for="f in filters" :key="f.key" class="ld-chip"
              :class="{ active: emailStore.currentFilter === f.key }"
              @click="setFilter(f.key)">{{ f.label }}</button>
          </div>
          <div class="ld-search" @click="ui.toggleCommandPalette()">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
              <circle cx="11" cy="11" r="8" /><line x1="21" y1="21" x2="16.65" y2="16.65" />
            </svg>
            <span>Search...</span>
            <kbd>⌘K</kbd>
          </div>
        </div>
        <EmailList />
      </div>
    </Transition>

    <!-- 列表遮罩 -->
    <Transition name="fade">
      <div v-if="ui.listDrawerOpen" class="list-backdrop" @click="ui.closeListDrawer()" />
    </Transition>

    <!-- 标签栏 -->
    <div v-if="ui.openTabs.length > 0 && !ui.zenMode" class="tab-bar">
      <div class="tab-bar-inner">
        <div v-for="tab in ui.openTabs" :key="tab.id" class="tab"
          :class="{ active: tab.id === ui.activeTabId }"
          @click="ui.switchTab(tab.id)"
        >
          <span class="tab-color" :style="{ background: senderColor(tab.senderEmail) }" />
          <span class="tab-sender">{{ tab.senderName }}</span>
          <span class="tab-subject">{{ tab.subject }}</span>
          <button class="tab-close" @click.stop="ui.closeTab(tab.id)">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round">
              <line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </div>
      </div>
      <button v-if="ui.openTabs.length > 1" class="tab-card-btn" title="3D card view (`)" @click="ui.cardViewOpen = true">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <rect x="2" y="3" width="20" height="14" rx="2" /><path d="M8 21h8" /><path d="M12 17v4" />
        </svg>
      </button>
    </div>

    <!-- 邮件舞台（主内容区） -->
    <div ref="emailStageRef" class="email-stage" :class="{ 'has-tabs': ui.openTabs.length > 0 }">
      <!-- Morph 展开动画层 -->
      <Transition name="morph">
        <div v-if="morphing && morphRect" class="morph-overlay"
          :style="{
            '--morph-x': morphRect.x + 'px',
            '--morph-y': morphRect.y + 'px',
            '--morph-w': morphRect.w + 'px',
            '--morph-h': morphRect.h + 'px',
            '--morph-color': morphColor,
          }"
        />
      </Transition>

      <!-- 邮件详情（全屏） -->
      <Transition :name="morphReverse ? 'detail-shrink' : 'detail-grow'">
        <EmailDetail v-if="emailStore.selectedEmail" :key="emailStore.selectedEmail.id" />
      </Transition>

      <!-- 加载中提示（morph 展开后、邮件还没到） -->
      <div v-if="morphing && !morphRect && !emailStore.selectedEmail" class="loading-stage">
        <div class="loading-spinner" />
        <p class="loading-quip">{{ loadingQuip }}</p>
      </div>

      <!-- 空态：气泡 -->
      <div v-if="!emailStore.selectedEmail && !morphing" class="bubble-stage"
        :data-folder="folderTheme.key"
        :style="{
          '--mx': mx,
          '--my': my,
          '--folder-hue': folderTheme.hue,
          '--folder-accent': folderAccent,
          '--folder-glow': folderGlow,
        }">
        <div v-if="bubbleEmails.length === 0" class="empty-hint">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round">
            <path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z"/>
            <polyline points="22,6 12,13 2,6"/>
          </svg>
          <p>Your inbox is empty</p>
        </div>

        <div v-for="(email, i) in bubbleEmails" :key="email.id"
          class="email-bubble"
          :style="getBubbleStyle(i, bubbleEmails.length)"
          @pointerdown="onBubblePointerDown($event, email.id)"
          @pointermove="onBubblePointerMove"
          @pointerup="onBubblePointerUp"
          @mouseenter="!isDragging && onBubbleMouseEnter($event, email.id)"
          @mouseleave="onBubbleMouseLeave()"
        >
          <div class="bubble-avatar" :style="{ background: getBubbleColorSoft(email), color: getBubbleColor(email), borderColor: getBubbleColor(email) }">
            {{ getBubbleInitials(email) }}
          </div>
          <div class="bubble-content">
            <span class="bubble-sender" :style="{ color: getBubbleColor(email) }">
              {{ email.from?.[0]?.name || email.from?.[0]?.email || 'Unknown' }}
            </span>
            <span class="bubble-subject">{{ email.subject || '(no subject)' }}</span>
            <span class="bubble-preview">{{ email.preview?.slice(0, 60) }}</span>
          </div>
          <span class="bubble-unread" v-if="!email.keywords?.['$seen']" :style="{ background: getBubbleColor(email) }" />
        </div>

        <!-- Quick Peek 悬浮预览 -->
        <Transition name="peek">
          <div v-if="peekEmail" class="quick-peek" :style="{ top: peekPos.y + 'px', left: peekPos.x + 'px' }">
            <div class="peek-header">
              <span class="peek-sender" :style="{ color: getBubbleColor(peekEmail) }">
                {{ peekEmail.from?.[0]?.name || peekEmail.from?.[0]?.email }}
              </span>
              <span class="peek-date">{{ new Date(peekEmail.receivedAt || '').toLocaleDateString() }}</span>
            </div>
            <div class="peek-subject">{{ peekEmail.subject || '(no subject)' }}</div>
            <div class="peek-body">{{ peekEmail.preview?.slice(0, 160) }}</div>
          </div>
        </Transition>

        <p v-if="bubbleEmails.length > 0" class="stage-hint">
          hover left edge to browse · click a bubble to read · ` to switch cards
        </p>
      </div>
    </div>

    <!-- 3D 卡片视图 -->
    <Transition name="card-view">
      <CardView
        v-if="ui.cardViewOpen && ui.openTabs.length > 1"
        :tabs="ui.openTabs"
        :active-tab-id="ui.activeTabId"
        @select="onCardSelect"
        @close="ui.cardViewOpen = false"
      />
    </Transition>
  </div>
</template>

<style scoped>
/* ══════════════════════════ STAGE ══════════════════════════ */
.stage {
  width: 100%;
  height: 100%;
  position: relative;
  overflow: hidden;
}

.stage-ambient {
  position: absolute;
  inset: 0;
  z-index: 0;
  pointer-events: none;
  background:
    radial-gradient(ellipse at calc(30% + calc(var(--mx, 0) * -3px)) calc(20% + calc(var(--my, 0) * -3px)),
      hsla(var(--ambient-hue, 250), 40%, 65%, 0.05) 0%, transparent 60%),
    radial-gradient(ellipse at 70% 80%,
      hsla(calc(var(--ambient-hue, 250) + 40), 35%, 60%, 0.03) 0%, transparent 50%);
  animation: ambientBreath 12s ease-in-out infinite;
  transition: background 1.5s ease;
}

@keyframes ambientBreath {
  0%, 100% { opacity: 0.8; }
  50% { opacity: 1; }
}

/* ══════════════════════════ LIST TRIGGER ══════════════════════════ */
.list-trigger {
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  width: 12px;
  z-index: var(--z-chrome, 100);
  display: flex;
  align-items: center;
  justify-content: center;
}
.trigger-hint {
  width: 16px;
  height: 36px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--c-t4);
  opacity: 0;
  transition: opacity 0.3s;
}
.trigger-hint svg {
  width: 12px;
  height: 12px;
}
.list-trigger:hover .trigger-hint {
  opacity: 0.6;
}

/* ══════════════════════════ LIST DRAWER ══════════════════════════ */
/* sidebar 模式：列表和侧边栏无缝一体 */
.list-drawer {
  position: fixed;
  left: var(--sidebar-w, 58px);
  top: 0;
  bottom: 0;
  width: 320px;
  z-index: var(--z-chrome, 100);
  background: var(--c-sidebar-bg);
  border-right: 1px solid var(--c-border);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
/* dock 模式：列表贴左边缘 */
.list-drawer.dock-mode {
  left: 0;
  background: var(--c-bg2);
}

.drawer-enter-active { animation: drawerIn 0.3s var(--spring); }
.drawer-leave-active { animation: drawerIn 0.2s var(--ease) reverse; }
@keyframes drawerIn {
  from { transform: translateX(-100%); opacity: 0; }
}

.list-backdrop {
  position: absolute;
  inset: 0;
  z-index: calc(var(--z-chrome, 100) - 1);
}
.fade-enter-active { transition: opacity 0.3s; }
.fade-leave-active { transition: opacity 0.2s; }
.fade-enter-from, .fade-leave-to { opacity: 0; }

/* ── Drawer head ── */
.ld-head {
  padding: 20px 18px 12px;
  flex-shrink: 0;
}
.ld-title-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 14px;
}
.ld-title {
  font-size: 15px;
  font-weight: 620;
  color: var(--c-t0);
  letter-spacing: -0.2px;
}
.ld-badge {
  font-size: 9.5px;
  font-weight: 580;
  color: var(--c-primary-text);
  background: var(--c-primary-soft);
  padding: 2px 7px;
  border-radius: 8px;
}
.ld-close {
  margin-left: auto;
  width: 24px;
  height: 24px;
  border-radius: 6px;
  border: none;
  background: transparent;
  color: var(--c-t4);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: background 0.1s, color 0.1s;
}
.ld-close:hover { background: var(--c-hover); color: var(--c-t1); }
.ld-close svg { width: 12px; height: 12px; }

.ld-filters {
  display: flex;
  gap: 3px;
  margin-bottom: 10px;
}
.ld-chip {
  height: 24px;
  padding: 0 10px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: var(--c-t3);
  font-size: 11px;
  font-weight: 460;
  font-family: var(--font);
  cursor: pointer;
  transition: all 0.12s var(--ease);
}
.ld-chip:hover { color: var(--c-t1); background: var(--c-hover); }
.ld-chip.active {
  background: var(--c-primary-soft);
  color: var(--c-primary-text);
  font-weight: 520;
}

.ld-search {
  height: 32px;
  background: var(--c-bg);
  border: 1px solid transparent;
  border-radius: 8px;
  display: flex;
  align-items: center;
  padding: 0 10px;
  gap: 6px;
  cursor: pointer;
  transition: border-color 0.15s, background 0.15s;
}
.ld-search:hover { border-color: var(--c-border); background: var(--c-input); }
.ld-search svg { color: var(--c-t4); width: 13px; height: 13px; flex-shrink: 0; }
.ld-search span { flex: 1; font-size: 12px; color: var(--c-t4); }
.ld-search kbd {
  font-family: var(--mono);
  font-size: 9.5px;
  color: var(--c-t4);
  background: var(--c-bg2);
  padding: 1px 4px;
  border-radius: 3px;
  border: 1px solid var(--c-border);
}

/* ══════════════════════════ TAB BAR ══════════════════════════ */
.tab-bar {
  position: relative;
  z-index: var(--z-panel-header, 10);
  display: flex;
  align-items: center;
  padding: 6px 16px;
  background: color-mix(in srgb, var(--c-bg2) 75%, transparent);
  backdrop-filter: blur(14px);
  border-bottom: 1px solid var(--c-border);
  gap: 4px;
}
.tab-bar-inner {
  display: flex;
  gap: 2px;
  flex: 1;
  overflow-x: auto;
  scrollbar-width: none;
}
.tab-bar-inner::-webkit-scrollbar { display: none; }
.tab-bar-actions {
  flex-shrink: 0;
}

.tab {
  display: flex;
  align-items: center;
  gap: 6px;
  height: 32px;
  padding: 0 12px 0 4px;
  border-radius: 8px;
  border: 1px solid transparent;
  background: transparent;
  color: var(--c-t3);
  font-size: 12px;
  font-family: var(--font);
  cursor: pointer;
  white-space: nowrap;
  max-width: 200px;
  transition: all 0.15s var(--ease);
  position: relative;
}
.tab:hover {
  background: var(--c-hover);
  color: var(--c-t1);
}
.tab.active {
  background: var(--c-bg2);
  color: var(--c-t0);
  border-color: var(--c-border);
  box-shadow: var(--c-card-shadow);
}
.tab-color {
  width: 3px;
  height: 14px;
  border-radius: 2px;
  flex-shrink: 0;
}
.tab-sender {
  font-weight: 540;
  max-width: 60px;
  overflow: hidden;
  text-overflow: ellipsis;
}
.tab-subject {
  opacity: 0.6;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 80px;
}
.tab-close {
  width: 16px;
  height: 16px;
  border-radius: 4px;
  border: none;
  background: transparent;
  color: var(--c-t4);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  opacity: 0;
  transition: opacity 0.1s, background 0.1s, color 0.1s;
  flex-shrink: 0;
  margin-left: auto;
  padding: 0;
}
.tab:hover .tab-close,
.tab.active .tab-close { opacity: 1; }
.tab-close:hover { background: var(--c-hover); color: var(--c-t0); }
.tab-close svg { width: 10px; height: 10px; }

.tab-card-btn {
  width: 28px;
  height: 28px;
  border-radius: 6px;
  border: 1px solid var(--c-border);
  background: var(--c-bg2);
  color: var(--c-t3);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  margin-left: 4px;
  transition: all 0.12s var(--ease);
}
.tab-card-btn:hover {
  border-color: var(--c-border2);
  color: var(--c-t0);
  transform: translateY(-1px);
  box-shadow: var(--c-card-shadow);
}
.tab-card-btn:active { transform: scale(0.95); }
.tab-card-btn svg { width: 14px; height: 14px; }

/* ══════════════════════════ EMAIL STAGE ══════════════════════════ */
.email-stage {
  position: relative;
  z-index: 1;
  flex: 1;
  height: 100%;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
}
.email-stage.has-tabs {
  height: calc(100% - 45px);
}

/* ══════════════════════════ MORPH OVERLAY ══════════════════════════ */
.morph-overlay {
  position: fixed;
  z-index: 100;
  border-radius: 16px;
  background: var(--morph-color, var(--c-primary-soft));
  opacity: 0.12;
  animation: morphExpand 0.4s cubic-bezier(0.22, 0.68, 0, 1.1) forwards;
  pointer-events: none;
}
@keyframes morphExpand {
  0% {
    left: var(--morph-x);
    top: var(--morph-y);
    width: var(--morph-w);
    height: var(--morph-h);
    border-radius: 16px;
    opacity: 0.18;
  }
  100% {
    left: 0;
    top: 0;
    width: 100vw;
    height: 100vh;
    border-radius: 0;
    opacity: 0;
  }
}

/* 邮件入场动画 */
.detail-grow-enter-active {
  animation: detailIn 0.38s cubic-bezier(0.22, 1, 0.36, 1);
}
.detail-grow-leave-active {
  animation: detailIn 0.2s ease reverse;
}
@keyframes detailIn {
  from { opacity: 0; transform: scale(0.96) translateY(8px); }
  to { opacity: 1; transform: scale(1) translateY(0); }
}

/* 邮件关闭收缩 */
.detail-shrink-enter-active {
  animation: detailIn 0.38s cubic-bezier(0.22, 1, 0.36, 1);
}
.detail-shrink-leave-active {
  animation: detailShrink 0.32s cubic-bezier(0.55, 0, 1, 0.45) forwards;
}
@keyframes detailShrink {
  from { opacity: 1; transform: scale(1); }
  to { opacity: 0; transform: scale(0.92); }
}

/* ══════════════════════════ LOADING STAGE ══════════════════════════ */
.loading-stage {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 16px;
  z-index: 5;
  animation: fadeIn 0.3s ease;
}
.loading-spinner {
  width: 28px;
  height: 28px;
  border: 2.5px solid var(--c-border);
  border-top-color: var(--c-primary);
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}
@keyframes spin {
  to { transform: rotate(360deg); }
}
.loading-quip {
  font-size: 13px;
  color: var(--c-t3);
  font-weight: 420;
  letter-spacing: 0.2px;
}
@keyframes fadeIn {
  from { opacity: 0; }
  to { opacity: 1; }
}

/* ══════════════════════════ BUBBLE STAGE ══════════════════════════ */
.bubble-stage {
  position: relative;
  flex: 1;
  overflow: hidden;
  animation: bubbleStageIn 0.5s cubic-bezier(0.22, 1, 0.36, 1);
}
@keyframes bubbleStageIn {
  from { opacity: 0; }
  to { opacity: 1; }
}

.empty-hint {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  display: flex;
  flex-direction: column;
  align-items: center;
  /* 图标 + 文字两块之间的垂直呼吸 */
  gap: var(--sp-4, 16px);
  color: var(--c-t-meta);
}
.empty-hint svg { width: 48px; height: 48px; opacity: 0.3; }
.empty-hint p { font-size: 14px; font-weight: 420; }

.email-bubble {
  position: absolute;
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px 18px;
  background: var(--c-bg2);
  border: 1px solid var(--c-border);
  border-radius: 16px;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.04);
  cursor: grab;
  max-width: 280px;
  z-index: 2;
  user-select: none;
  touch-action: none;
  will-change: transform;
  /* 只用 translateY 做浮动，不碰 margin/top 避免布局抖动 */
  animation: bubbleFloat var(--float-dur, 6s) ease-in-out infinite;
  animation-delay: var(--float-delay, 0s);
  transition: box-shadow 0.25s, border-color 0.2s;
}
.email-bubble:hover {
  box-shadow: 0 6px 24px rgba(0, 0, 0, 0.07);
  border-color: var(--c-border2);
  z-index: 5;
}
.email-bubble:active,
.email-bubble.dragging {
  cursor: grabbing;
  animation-play-state: paused;
  z-index: 10;
  box-shadow: 0 12px 36px rgba(0, 0, 0, 0.1);
}

@keyframes bubbleFloat {
  0%, 100% { transform: translateY(0); }
  50% { transform: translateY(-10px); }
}

.bubble-avatar {
  width: 38px;
  height: 38px;
  border-radius: var(--r-round, 999px);
  border: 1.5px solid;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 640;
  flex-shrink: 0;
}

.bubble-content {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.bubble-sender {
  font-size: 12px;
  font-weight: 580;
}
.bubble-subject {
  font-size: 11.5px;
  font-weight: 450;
  color: var(--c-t1);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.bubble-preview {
  font-size: 10.5px;
  color: var(--c-t3);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.bubble-unread {
  position: absolute;
  top: -3px;
  right: -3px;
  width: 9px;
  height: 9px;
  border-radius: 50%;
  border: 2px solid var(--c-bg2);
  animation: unreadPulse 2s ease-in-out infinite;
}
@keyframes unreadPulse {
  0%, 100% { box-shadow: 0 0 0 0 currentColor; transform: scale(1); }
  50% { box-shadow: 0 0 0 4px transparent; transform: scale(1.15); }
}

/* ══════════════════════════ FOLDER THEMES ══════════════════════════ */
/* 基调：所有 folder 在 hover 时都用自己的 accent 描边 + 光晕 */
.bubble-stage .email-bubble:hover {
  border-color: var(--folder-accent, var(--c-border2));
  box-shadow: 0 6px 24px rgba(0, 0, 0, 0.07), 0 0 22px var(--folder-glow, transparent);
}

/* ── Sent：青蓝，气泡向右上"漂出去"的语义 ── */
.bubble-stage[data-folder="sent"] .email-bubble {
  animation-name: bubbleDrift;
}
@keyframes bubbleDrift {
  0%, 100% { transform: translate(0, 0); }
  50%      { transform: translate(6px, -10px); }
}

/* ── Starred：金色描边 + 呼吸光晕 ── */
.bubble-stage[data-folder="starred"] .email-bubble {
  border-color: hsla(42, 85%, 60%, 0.4);
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.04), 0 0 20px hsla(42, 90%, 60%, 0.18);
  animation-name: bubbleShimmer;
}
.bubble-stage[data-folder="starred"] .email-bubble:hover {
  box-shadow: 0 6px 28px rgba(0, 0, 0, 0.08), 0 0 32px hsla(42, 90%, 60%, 0.35);
}
@keyframes bubbleShimmer {
  0%, 100% { transform: translateY(0);    box-shadow: 0 2px 12px rgba(0,0,0,0.04), 0 0 20px hsla(42, 90%, 60%, 0.18); }
  50%      { transform: translateY(-10px); box-shadow: 0 4px 18px rgba(0,0,0,0.05), 0 0 28px hsla(42, 90%, 60%, 0.32); }
}

/* ── Drafts：虚线边、稍微降饱和，"未定稿"感 ── */
.bubble-stage[data-folder="drafts"] .email-bubble {
  border-style: dashed;
  border-color: hsla(220, 12%, 55%, 0.55);
  opacity: 0.9;
}

/* ── Archive：静止，冷蓝调 ── */
.bubble-stage[data-folder="archive"] .email-bubble {
  animation: none;
  transform: none;
  opacity: 0.92;
}

/* ── Trash / Junk：低饱和 + 小幅浮动 ── */
.bubble-stage[data-folder="trash"] .email-bubble,
.bubble-stage[data-folder="junk"] .email-bubble {
  opacity: 0.62;
  filter: saturate(0.65);
  animation-name: bubbleFloatDim;
}
@keyframes bubbleFloatDim {
  0%, 100% { transform: translateY(0); }
  50%      { transform: translateY(-4px); }
}

/* ══════════════════════════ QUICK PEEK ══════════════════════════ */
.quick-peek {
  position: fixed;
  z-index: 60;
  width: 260px;
  background: var(--c-bg2);
  border: 1px solid var(--c-border2);
  border-radius: 12px;
  box-shadow: 0 8px 32px rgba(0, 0, 0, 0.1);
  padding: 14px 16px;
  pointer-events: none;
}
.peek-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 6px;
}
.peek-sender {
  font-size: 12px;
  font-weight: 600;
}
.peek-date {
  font-size: 10px;
  color: var(--c-t4);
}
.peek-subject {
  font-size: 12.5px;
  font-weight: 520;
  color: var(--c-t0);
  margin-bottom: 6px;
  line-height: 1.35;
}
.peek-body {
  font-size: 11px;
  color: var(--c-t3);
  line-height: 1.5;
  display: -webkit-box;
  -webkit-line-clamp: 4;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.peek-enter-active { animation: peekIn 0.2s cubic-bezier(0.22, 1, 0.36, 1); }
.peek-leave-active { animation: peekIn 0.12s ease reverse; }
@keyframes peekIn {
  from { opacity: 0; transform: translateX(-6px) scale(0.96); }
  to { opacity: 1; transform: translateX(0) scale(1); }
}

.stage-hint {
  position: absolute;
  bottom: 80px;
  left: 50%;
  transform: translateX(-50%);
  font-size: 12px;
  color: var(--c-t4);
  letter-spacing: 0.3px;
  opacity: 0.7;
}

/* ══════════════════════════ CARD VIEW TRANSITION ══════════════════════════ */
.card-view-enter-active { animation: cardViewIn 0.35s cubic-bezier(0.22, 1, 0.36, 1); }
.card-view-leave-active { animation: cardViewIn 0.2s ease reverse; }
@keyframes cardViewIn {
  from { opacity: 0; backdrop-filter: blur(0); }
  to { opacity: 1; backdrop-filter: blur(20px); }
}

/* ══════════════════════════ ZEN MODE ══════════════════════════ */
.zen-active .tab-bar,
.zen-active .list-trigger {
  opacity: 0;
  pointer-events: none;
  transition: opacity 0.5s;
}
.zen-active:hover .tab-bar {
  opacity: 1;
  pointer-events: all;
}

/* ══════════════════════════ RESPONSIVE ══════════════════════════ */
@media (max-width: 900px) {
  .list-drawer { width: 100%; border-radius: 0; }
  .email-bubble { max-width: 220px; }
  .tab { max-width: 150px; }
  .quick-peek { display: none; }
}
</style>
