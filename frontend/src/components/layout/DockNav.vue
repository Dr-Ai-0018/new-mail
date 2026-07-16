<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, type Component } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { useEmailStore } from '@/stores/email'
import { useUiStore } from '@/stores/ui'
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
    ui.listDrawerOpen = true
    return
  }
  if (item.role) {
    const mb = emailStore.mailboxByRole(item.role)
    if (mb) {
      emailStore.selectMailbox(mb.id)
      ui.listDrawerOpen = true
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

function handleMouseMove(e: MouseEvent) {
  const dock = dockRef.value
  if (!dock) return
  const items = dock.querySelectorAll<HTMLElement>('.dk')
  items.forEach((d) => {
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
  const dock = dockRef.value
  if (!dock) return
  const items = dock.querySelectorAll<HTMLElement>('.dk')
  items.forEach((d) => {
    const icon = d.querySelector<HTMLElement>('.dk-i')
    if (icon) {
      icon.style.width = ''
      icon.style.height = ''
      icon.style.borderRadius = ''
      const svg = icon.querySelector<HTMLElement>('.dk-icon')
      if (svg) {
        svg.style.width = ''
        svg.style.height = ''
      }
    }
  })
}

// 事件通过模板 @mousemove / @mouseleave 绑定，无需手动挂载

/* ── 滚动感知(S18 决策④剩余部分):下滚收起,上滚召回 ──
   捕获所有滚动源(main .email-stage / detail / .list-drawer 等),
   按同源 lastY 增量判定方向,rAF 节流避免每帧写 reactive */
const scrollHidden = ref(false)
const lastScrollMap = new WeakMap<Element, number>()
let scrollRaf = 0

function handleScroll(e: Event) {
  const target = e.target as Element | Document
  const el = target instanceof Document ? document.scrollingElement : target
  if (!el) return
  const cur = (el as HTMLElement).scrollTop ?? 0
  const prev = lastScrollMap.get(el) ?? 0
  lastScrollMap.set(el, cur)
  const dy = cur - prev
  if (scrollRaf) return
  scrollRaf = requestAnimationFrame(() => {
    scrollRaf = 0
    // 阈值:靠近顶部一律显示;下滚 >6px 收起;上滚 >6px 召回
    if (cur < 40) { scrollHidden.value = false; return }
    if (dy > 6) scrollHidden.value = true
    else if (dy < -6) scrollHidden.value = false
  })
}

onMounted(() => document.addEventListener('scroll', handleScroll, { capture: true, passive: true }))
onUnmounted(() => {
  document.removeEventListener('scroll', handleScroll, { capture: true } as EventListenerOptions)
  if (scrollRaf) cancelAnimationFrame(scrollRaf)
})
</script>

<template>
  <div v-if="ui.navMode === 'dock'" class="dock-wrap" :class="{ 'scroll-hidden': scrollHidden }">
    <div ref="dockRef" class="dock" @mousemove="handleMouseMove" @mouseleave="handleMouseLeave">
      <div
        v-for="item in navItems"
        :key="item.key"
        class="dk"
        :class="{ active: isActive(item), disabled: item.disabled }"
        @click="handleNav(item)"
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
        :class="{ disabled: item.disabled }"
        @click="handleNav(item)"
      >
        <div class="dk-tip">{{ item.label }}</div>
        <div class="dk-i">
          <component :is="item.icon" class="dk-icon" />
        </div>
      </div>

      <div class="dk-sep" />

      <div class="dk" :class="{ active: isActive({ role: 'trash' }) }" @click="handleNav({ key: 'trash', role: 'trash' })">
        <div class="dk-tip">{{ t('nav.trash') }}</div>
        <div class="dk-i">
          <TrashOutline class="dk-icon" />
        </div>
      </div>

      <div class="dk-sep" />

      <div class="dk dk-compose" @click="ui.toggleCompose()">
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
  padding-bottom: 12px;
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
  margin: 0 5px;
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
</style>
