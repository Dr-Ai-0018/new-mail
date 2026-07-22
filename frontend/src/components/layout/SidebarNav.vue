<script setup lang="ts">
import { computed, type Component } from 'vue'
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
  SettingsOutline,
  AddOutline,
} from '@vicons/ionicons5'

const { t } = useI18n()
const router = useRouter()
const emailStore = useEmailStore()
const ui = useUiStore()

interface NavItemDef {
  key: string
  icon: Component
  label: string
  role?: string
  disabled?: boolean
  route?: string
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

const bottomItems = computed<NavItemDef[]>(() => [
  { key: 'trash',    icon: TrashOutline,    label: t('nav.trash'),         role: 'trash' },
  { key: 'settings', icon: SettingsOutline, label: t('profile.settings'), route: '/settings' },
])

function handleNav(item: { key: string; role?: string; disabled?: boolean; route?: string }) {
  if (item.disabled) return
  if (item.route) {
    router.push(item.route)
    return
  }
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

function isActive(item: { key: string; role?: string; route?: string }) {
  if (item.route) return router.currentRoute.value.path === item.route
  if (item.key === 'starred') return emailStore.isStarredView
  if (!item.role) return false
  const mb = emailStore.mailboxByRole(item.role)
  return !emailStore.isStarredView && mb?.id === emailStore.currentMailboxId
}

function getBadge(item: { role?: string }) {
  if (item.role === 'inbox') return emailStore.inboxUnread || undefined
  return undefined
}
</script>

<template>
  <div v-if="ui.navMode === 'sidebar'" class="sidebar">
    <div class="sb-logo">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z"/>
        <polyline points="22,6 12,13 2,6"/>
      </svg>
    </div>

    <div class="sb-compose" @click="ui.toggleCompose()">
      <span class="sb-tip">{{ t('nav.compose') }}</span>
      <AddOutline class="sb-icon" />
    </div>

    <div class="sb-sep" />

    <div
      v-for="item in navItems"
      :key="item.key"
      class="sb-item"
      :class="{ active: isActive(item), disabled: item.disabled }"
      @click="handleNav(item)"
    >
      <span class="sb-tip">{{ item.label }}</span>
      <span v-if="getBadge(item)" class="sb-badge">{{ getBadge(item) }}</span>
      <component :is="item.icon" class="sb-icon" />
    </div>

    <div class="sb-sep" />

    <div
      v-for="item in extraItems"
      :key="item.key"
      class="sb-item"
      :class="{ disabled: item.disabled }"
      @click="handleNav(item)"
    >
      <span class="sb-tip">{{ item.label }}</span>
      <component :is="item.icon" class="sb-icon" />
    </div>

    <div class="sb-spacer" />
    <div class="sb-sep" />

    <div
      v-for="item in bottomItems"
      :key="item.key"
      class="sb-item"
      :class="{ active: isActive(item), disabled: item.disabled }"
      @click="handleNav(item)"
    >
      <span class="sb-tip">{{ item.label }}</span>
      <component :is="item.icon" class="sb-icon" />
    </div>
  </div>
</template>

<style scoped>
.sidebar {
  width: var(--sidebar-w);
  background: var(--c-sidebar-bg);
  border-right: 1px solid var(--c-border);
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 14px 0;
  gap: 1px;
  flex-shrink: 0;
  /* z-index 比 list-drawer 高 1:drawer 从 translateX(-100%) 滑入时,
     途中会横穿 sidebar 位置(0 - sidebar-w);同层时 drawer 会盖住
     sidebar 图标,视觉上是"擦一遍再露出",很割裂。把 sidebar 抬 1 层,
     drawer 从 sidebar 底下平滑滑入,不再破坏侧栏。仍在 overlay 200 之下。 */
  z-index: calc(var(--z-chrome, 100) + 1);
  transition: border-color 0.2s;
}
:global([data-nav='sidebar'].list-open) .sidebar {
  border-right-color: transparent;
}

.sb-compose {
  width: 34px;
  height: 34px;
  border-radius: 9px;
  background: var(--c-gradient2);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  position: relative;
  color: #fff;
  box-shadow: 0 2px 8px rgba(91, 91, 214, 0.2);
  transition: filter 0.12s, transform 0.15s var(--spring), box-shadow 0.2s;
}
.sb-compose:hover {
  filter: brightness(1.1);
  transform: scale(1.08);
  box-shadow: 0 4px 14px rgba(91, 91, 214, 0.3);
}
.sb-compose:active {
  transform: scale(0.95);
}
.sb-compose .sb-icon {
  width: 18px;
  height: 18px;
  color: #fff;
}

.sb-logo {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  background: var(--c-gradient2);
  display: flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 16px;
  box-shadow: 0 2px 8px rgba(91, 91, 214, 0.18);
  transition: transform 0.2s var(--spring), box-shadow 0.2s;
  cursor: pointer;
}
.sb-logo:hover {
  transform: scale(1.08);
  box-shadow: 0 4px 14px rgba(91, 91, 214, 0.25);
}
.sb-logo svg {
  width: 16px;
  height: 16px;
  color: #fff;
}

.sb-item {
  width: 38px;
  height: 38px;
  border-radius: 9px;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  position: relative;
  color: var(--c-t3);
  transition: background 0.12s var(--ease), color 0.12s var(--ease), transform 0.15s var(--spring);
}
.sb-item:hover {
  background: var(--c-hover);
  color: var(--c-t1);
  transform: scale(1.06);
}
.sb-item:active {
  transform: scale(0.95);
}
.sb-item.disabled {
  opacity: 0.35;
  cursor: default;
}
.sb-item.disabled:hover {
  background: transparent;
  transform: none;
  color: var(--c-t3);
}
.sb-item.active {
  background: var(--c-sidebar-active);
  color: var(--c-primary-text);
}
.sb-item.active::before {
  content: '';
  position: absolute;
  left: calc(var(--sidebar-w) / -2 + 8px);
  width: 3px;
  height: 16px;
  border-radius: 0 2px 2px 0;
  background: var(--c-sidebar-indicator);
}

.sb-icon {
  width: 18px;
  height: 18px;
}

.sb-badge {
  position: absolute;
  top: 3px;
  right: 3px;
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
  animation: badgePop 0.4s var(--bounce);
}

.sb-tip {
  position: absolute;
  left: calc(100% + 8px);
  padding: 4px 10px;
  background: var(--c-t0);
  color: var(--c-bg);
  font-size: 11.5px;
  font-weight: 500;
  border-radius: 6px;
  white-space: nowrap;
  opacity: 0;
  transform: translateX(-3px);
  transition: opacity 0.1s, transform 0.1s;
  pointer-events: none;
  z-index: 100;
}
.sb-item:hover .sb-tip {
  opacity: 1;
  transform: translateX(0);
}

.sb-spacer {
  flex: 1;
}
.sb-sep {
  width: 22px;
  height: 1px;
  /* token 化 margin + 统一到 --c-border2(与 .dk-sep / .rd-header-sep
     同层),原来的 --c-border 会略淡,视觉上分隔线不如另两个明显。 */
  background: var(--c-border2);
  margin: var(--sp-1, 4px) 0;
}
</style>
