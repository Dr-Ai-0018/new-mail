<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch, type Component } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { useEmailStore } from '@/stores/email'
import { useUiStore } from '@/stores/ui'
import { useDockScroll } from '@/composables/useDockScroll'
import { prefersReducedMotion, onReducedMotionChange } from '@/composables/useReducedMotion'
import {
  MailOutline,
  StarOutline,
  SendOutline,
  CreateOutline,
  ArchiveOutline,
  PeopleOutline,
  CalendarOutline,
  TrashOutline,
  AddOutline,
} from '@vicons/ionicons5'

const { t } = useI18n()
const router = useRouter()
const emailStore = useEmailStore()
const ui = useUiStore()

const dockRef = ref<HTMLElement | null>(null)

interface NavItemDef {
  key: string
  icon: Component
  label: string
  role?: string
  disabled?: boolean
}

const navItems = computed<NavItemDef[]>(() => [
  { key: 'inbox',   icon: MailOutline,    label: t('nav.inbox'),   role: 'inbox' },
  { key: 'starred', icon: StarOutline,    label: t('nav.starred') },
  { key: 'sent',    icon: SendOutline,    label: t('nav.sent'),    role: 'sent' },
  { key: 'drafts',  icon: CreateOutline,  label: t('nav.drafts'),  role: 'drafts' },
  { key: 'archive', icon: ArchiveOutline, label: t('nav.archive'), role: 'archive' },
])

const extraItems = computed<NavItemDef[]>(() => [
  { key: 'contacts', icon: PeopleOutline,   label: t('nav.contactsComingSoon'), disabled: true },
  { key: 'calendar', icon: CalendarOutline, label: t('nav.calendarComingSoon'), disabled: true },
])

function handleNav(item: { key: string; role?: string; disabled?: boolean }) {
  if (item.disabled) return
  if (item.key === 'starred') {
    emailStore.selectStarred()
    router.push('/mail/starred')
    ui.openListDrawer('action')
    return
  }
  if (item.role) {
    const mb = emailStore.mailboxByRole(item.role)
    if (mb) {
      emailStore.selectMailbox(mb.id)
      router.push(`/mail/${item.key}`)
      ui.openListDrawer('action')
    }
  }
}

function isActive(item: { key?: string; role?: string }) {
  if (item.key === 'starred') return emailStore.isStarredView
  if (!item.role) return false
  const mb = emailStore.mailboxByRole(item.role)
  return !emailStore.isStarredView && mb?.id === emailStore.currentMailboxId
}

function getBadge(item: { role?: string }) {
  if (item.role === 'inbox') return emailStore.inboxUnread || undefined
  return undefined
}

// mac 式 hover 放大靠 JS 直写 inline style,CSS !important 覆盖不到。
// prefers-reduced-motion 时跳过写入,并订阅偏好变化,false→true 立即复位
// (哪怕鼠标停在 Dock 上不动)。
function clearDkInlineScale(dk: HTMLElement) {
  const icon = dk.querySelector<HTMLElement>('.dk-i')
  if (!icon) return
  icon.style.width = ''
  icon.style.height = ''
  icon.style.borderRadius = ''
  const svg = icon.querySelector<HTMLElement>('.dk-icon')
  if (svg) {
    svg.style.width = ''
    svg.style.height = ''
  }
}

function resetDockInlineScale() {
  const dock = dockRef.value
  if (!dock) return
  dock.querySelectorAll<HTMLElement>('.dk').forEach(clearDkInlineScale)
}

function handleMouseMove(e: MouseEvent) {
  if (prefersReducedMotion()) return
  const dock = dockRef.value
  if (!dock) return
  const items = dock.querySelectorAll<HTMLElement>('.dk')
  items.forEach((d) => {
    // Disabled 项不参与 mac-dock 放大:主动清掉可能残留的 inline 尺寸
    // (例如切换 disabled 前遗留下来的),避免"禁用了还在鼓包"的错觉。
    if (d.classList.contains('disabled')) {
      clearDkInlineScale(d)
      return
    }
    const r = d.getBoundingClientRect()
    const cx = r.left + r.width / 2
    const dist = Math.abs(e.clientX - cx)
    const s = Math.max(1, 1.5 - (dist / 110) * 0.5)
    const icon = d.querySelector<HTMLElement>('.dk-i')
    if (icon) {
      icon.style.width = `${42 * s}px`
      icon.style.height = `${42 * s}px`
      icon.style.borderRadius = `${11 + (s - 1) * 4}px`
      const svg = icon.querySelector<HTMLElement>('.dk-icon')
      if (svg) {
        svg.style.width = `${20 * s}px`
        svg.style.height = `${20 * s}px`
      }
    }
  })
}

function handleMouseLeave() {
  resetDockInlineScale()
}

// Enter / Space:在 role=button 的 div 上补齐标准键盘语义(与 click 同源触发)。
// - preventDefault:阻止 Space 滚动页面。
// - stopPropagation:阻止事件冒到 document,避免被 AppLayout 全局 keydown
//   同一次 Enter 再次识别为"打开聚焦邮件"(emailStore.openFocused()),否则
//   "切收件箱同时开/标已读邮件"这种双重触发就会出现。disabled 项亦拦截,
//   避免 disabled Enter 仍打到全局 handler。
function handleDkKey(e: KeyboardEvent, item: { key: string; role?: string; disabled?: boolean }) {
  if (e.key !== 'Enter' && e.key !== ' ') return
  e.preventDefault()
  e.stopPropagation()
  if (item.disabled) return
  handleNav(item)
}

// 偏好从 false → true 时立即复位 inline scale,不依赖 mouseleave。
let motionUnsub: (() => void) | null = null
onMounted(() => {
  motionUnsub = onReducedMotionChange((reduce) => {
    if (reduce) resetDockInlineScale()
  })
})

// 事件通过模板 @mousemove / @mouseleave 绑定，无需手动挂载

/* ── 滚动感知(S18 决策④剩余部分):下滚收起,上滚召回 ──
   仅监听 MailboxView 注册的主阅读容器(.email-stage);
   Sidebar/list-drawer/命令面板等的滚动都不会污染 Dock。
   切邮件/邮箱/nav-mode/overlay 时统一 resetVisibility()。 */
const { hidden: scrollHidden, resetVisibility } = useDockScroll()

const overlayOpen = computed(
  () => ui.commandPaletteOpen || ui.composeOpen || ui.shortcutsHelpOpen || ui.cardViewOpen,
)

const resetSignal = computed(() => ({
  navMode: ui.navMode,
  mailboxId: emailStore.currentMailboxId,
  starred: emailStore.isStarredView,
  selectedId: emailStore.selectedEmail?.id ?? null,
  listDrawer: ui.listDrawerOpen,
  overlay: overlayOpen.value,
  zen: ui.zenMode,
  route: router.currentRoute.value.fullPath,
}))

watch(resetSignal, () => resetVisibility(), { deep: false })

// 组件卸载时清空显隐状态(不动 activeEl,由 MailboxView 管注册/注销)
onUnmounted(() => {
  resetVisibility()
  motionUnsub?.()
  motionUnsub = null
})
</script>

<template>
  <div v-if="ui.navMode === 'dock'" class="dock-wrap" :class="{ 'scroll-hidden': scrollHidden }">
    <div ref="dockRef" class="dock" @mousemove="handleMouseMove" @mouseleave="handleMouseLeave">
      <div
        v-for="item in navItems"
        :key="item.key"
        class="dk"
        role="button"
        :tabindex="item.disabled ? -1 : 0"
        :aria-disabled="item.disabled ? 'true' : undefined"
        :aria-label="item.label"
        :class="{ active: isActive(item), disabled: item.disabled }"
        @click="handleNav(item)"
        @keydown="handleDkKey($event, item)"
      >
        <div class="dk-tip">{{ item.label }}</div>
        <div v-if="getBadge(item)" class="dk-badge">{{ getBadge(item) }}</div>
        <div class="dk-i">
          <component :is="item.icon" class="dk-icon" />
        </div>
      </div>

      <div class="dk-sep" />

      <div
        v-for="item in extraItems"
        :key="item.key"
        class="dk"
        role="button"
        :tabindex="item.disabled ? -1 : 0"
        :aria-disabled="item.disabled ? 'true' : undefined"
        :aria-label="item.label"
        :class="{ disabled: item.disabled }"
        @click="handleNav(item)"
        @keydown="handleDkKey($event, item)"
      >
        <div class="dk-tip">{{ item.label }}</div>
        <div class="dk-i">
          <component :is="item.icon" class="dk-icon" />
        </div>
      </div>

      <div class="dk-sep" />

      <div
        class="dk"
        role="button"
        tabindex="0"
        :aria-label="t('nav.trash')"
        :class="{ active: isActive({ key: 'trash', role: 'trash' }) }"
        @click="handleNav({ key: 'trash', role: 'trash' })"
        @keydown="handleDkKey($event, { key: 'trash', role: 'trash' })"
      >
        <div class="dk-tip">{{ t('nav.trash') }}</div>
        <div class="dk-i">
          <TrashOutline class="dk-icon" />
        </div>
      </div>

      <div class="dk-sep" />

      <div
        class="dk dk-compose"
        role="button"
        tabindex="0"
        :aria-label="t('nav.compose')"
        @click="ui.toggleCompose()"
        @keydown.enter.stop.prevent="ui.toggleCompose()"
        @keydown.space.stop.prevent="ui.toggleCompose()"
      >
        <div class="dk-tip">{{ t('nav.compose') }}</div>
        <div class="dk-i">
          <AddOutline class="dk-icon" />
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.dock-wrap {
  position: fixed;
  bottom: 0;
  left: 0;
  right: 0;
  display: flex;
  justify-content: center;
  padding: 0 var(--sp-3, 12px)
    calc(var(--sp-3, 12px) + env(safe-area-inset-bottom, 0px));
  z-index: var(--z-chrome, 100);
  pointer-events: none;
  opacity: 0.35;
  transform: translateY(0);
  transition:
    opacity var(--t-slow, 0.3s) var(--ease),
    transform var(--t-slow, 0.3s) var(--ease);
}
.dock-wrap:hover {
  opacity: 1;
}
/* 滚动收起:下滚时 dock 滑出屏幕外,上滚立即召回;
   收起态屏蔽 hover(避免鼠标偶然靠近底部弹出,由上滚主动召回) */
.dock-wrap.scroll-hidden {
  opacity: 0;
  transform: translateY(110%);
  pointer-events: none;
}

.dock {
  display: flex;
  align-items: flex-end;
  gap: 3px;
  padding: 6px 10px;
  pointer-events: all;
  /* 窄屏 clamp:不得超出 viewport,左右均预留 gutter;
     宽屏由内容自然撑开,不超过合理上限。 */
  max-width: calc(100vw - 2 * var(--sp-3, 12px));
  box-sizing: border-box;
  overflow-x: auto;
  scrollbar-width: none;
}
.dock::-webkit-scrollbar {
  display: none;
}

.dk {
  display: flex;
  flex-direction: column;
  align-items: center;
  cursor: pointer;
  position: relative;
}

.dk-i {
  width: 42px;
  height: 42px;
  border-radius: 11px;
  display: flex;
  align-items: center;
  justify-content: center;
  transition:
    width 0.22s var(--spring),
    height 0.22s var(--spring),
    border-radius 0.22s var(--spring),
    background 0.1s,
    box-shadow 0.2s;
}

.dk-icon {
  width: 20px;
  height: 20px;
  color: var(--c-t2);
  transition: color 0.1s, width 0.22s var(--spring), height 0.22s var(--spring);
}

.dk:hover:not(.disabled) .dk-icon {
  color: var(--c-t0);
}
.dk:hover:not(.disabled) .dk-i {
  box-shadow: 0 0 16px var(--c-glow);
}
/* 键盘 focus 可视化(Tab 到位后主 icon 上出现 primary 环)。
   .dk 本体的 outline 关掉,让焦点视觉集中在 .dk-i 的圆角上,和 hover glow
   区分开;disabled 不给焦点提示。 */
.dk:focus-visible {
  outline: none;
}
.dk:focus-visible:not(.disabled) .dk-i {
  outline: 2px solid var(--c-primary);
  outline-offset: 3px;
}
/* 按下瞬间给 dock 图标一个轻微的按压反馈,和 hover/active 区分开;
   disabled 项无反馈,以免误导。 */
.dk:active:not(.disabled) .dk-i {
  transform: scale(0.94);
}
.dk.disabled {
  opacity: 0.35;
  cursor: default;
}

.dk.active .dk-i {
  background: var(--c-primary-soft);
}
.dk.active .dk-icon {
  color: var(--c-primary-text);
}
.dk.active::after {
  content: '';
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: var(--c-primary);
  position: absolute;
  bottom: -3px;
}

.dk-badge {
  position: absolute;
  top: -1px;
  right: -1px;
  min-width: 15px;
  height: 15px;
  background: var(--c-danger);
  color: #fff;
  font-size: 9px;
  font-weight: 600;
  border-radius: 7px;
  padding: 0 4px;
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 2;
  animation: badgePop 0.4s var(--bounce);
}

.dk-tip {
  position: absolute;
  bottom: calc(100% + 8px);
  padding: 4px 9px;
  background: var(--c-t0);
  color: var(--c-bg);
  font-size: 11px;
  font-weight: 500;
  border-radius: 5px;
  white-space: nowrap;
  opacity: 0;
  transform: translateY(3px) scale(0.95);
  transition: opacity 0.12s, transform 0.12s var(--spring);
  pointer-events: none;
}
.dk:hover .dk-tip {
  opacity: 1;
  transform: translateY(0) scale(1);
}

.dk-sep {
  width: 1px;
  height: 22px;
  background: var(--c-border2);
  /* margin 5→4 token 化,与 .sb-sep / .rd-header-sep 同层 */
  margin: 0 var(--sp-1, 4px);
  align-self: center;
}

.dk-compose .dk-i {
  background: var(--c-gradient2);
  box-shadow: 0 2px 8px rgba(91, 91, 214, 0.2);
}
.dk-compose .dk-icon {
  color: #fff !important;
}
.dk-compose:hover .dk-i {
  filter: brightness(1.1);
  box-shadow: 0 4px 16px rgba(91, 91, 214, 0.3) !important;
}

/* 窄屏收窄：390px 视口下 12 个元素 × 42px 会溢出。
   收缩 icon/gap/separator，保证所有主要图标均完整可见、可点击。 */
@media (max-width: 480px) {
  .dock {
    gap: 1px;
    padding: 5px 6px;
  }
  .dk-i {
    width: 32px;
    height: 32px;
    border-radius: 8px;
  }
  .dk-icon {
    width: 16px;
    height: 16px;
  }
  .dk-sep {
    height: 18px;
    /* Compact breakpoint exception:窄屏 (<480px) 下所有 icon/gap/sep 都要挤,
       margin 2px 是脱离 --sp-* 模数(4/8/12…)的窄屏纪律,不算遗漏。 */
    margin: 0 2px;
  }
}
</style>
