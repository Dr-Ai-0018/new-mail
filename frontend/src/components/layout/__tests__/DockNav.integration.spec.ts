import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { createI18n } from 'vue-i18n'
import { nextTick } from 'vue'

/**
 * Dock keyboard boundary:Dock 的 Enter/Space keydown 必须在
 * .dk 上被 stopPropagation,否则会冒到 AppLayout 挂在 document 的全局
 * keydown handler,同一次 Enter 触发 emailStore.openFocused(),出现
 * "切收件箱同时打开/标已读邮件"的双重触发。
 *
 * 本 spec 挂真实 AppLayout(不 stub DockNav),在真实事件冒泡链上验证。
 */

vi.mock('@/composables/useAppearancePrefs', () => ({
  useAppearancePrefs: () => ({
    toggleTheme: vi.fn(),
    toggleNavMode: vi.fn(),
  }),
}))

vi.mock('@/composables/useSettings', () => ({
  useSettings: () => ({ settings: { value: { shortcutsEnabled: true } } }),
}))

vi.mock('@/api/emails', () => ({
  getMailboxes: vi.fn(),
  listEmails: vi.fn(),
  getEmail: vi.fn(),
  markRead: vi.fn(),
  markUnread: vi.fn(),
  deleteEmail: vi.fn(),
  starEmail: vi.fn(),
  unstarEmail: vi.fn(),
  archiveEmail: vi.fn(),
  batchEmails: vi.fn(),
  getThread: vi.fn(),
}))

import AppLayout from '../AppLayout.vue'
import { useEmailStore } from '@/stores/email'
import { useUiStore } from '@/stores/ui'

const i18n = createI18n({
  legacy: false,
  locale: 'en',
  messages: {
    en: {
      nav: {
        inbox: 'Inbox', starred: 'Starred', sent: 'Sent', drafts: 'Drafts',
        archive: 'Archive', trash: 'Trash', compose: 'Compose',
        contactsComingSoon: 'Contacts', calendarComingSoon: 'Calendar',
      },
    },
  },
})

async function mountAppLayout() {
  const pinia = createPinia()
  setActivePinia(pinia)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:pathMatch(.*)*', component: { template: '<div />' } }],
  })
  await router.push('/mail/inbox')
  await router.isReady()
  const wrapper = mount(AppLayout, {
    global: {
      plugins: [pinia, router, i18n],
      // 不 stub DockNav —— 需要真实事件冒泡链
      stubs: {
        SidebarNav: true,
        TopBar: true,
        ComposeModal: true,
        UndoSendToast: true,
        CommandPalette: true,
        ShortcutsHelp: true,
      },
    },
    attachTo: document.body,
  })
  await flushPromises()
  return wrapper
}

describe('DockNav ↔ AppLayout global keydown integration', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('enabled .dk Enter does not trigger emailStore.openFocused()', async () => {
    const wrapper = await mountAppLayout()
    const store = useEmailStore()
    const spy = vi.spyOn(store, 'openFocused')
    // 排除 .dk-compose(点击是 toggleCompose,不进 handleNav)、排除 disabled
    const enabled = wrapper.find('.dk:not(.disabled):not(.dk-compose)').element as HTMLElement
    enabled.dispatchEvent(new KeyboardEvent('keydown', {
      key: 'Enter', bubbles: true, cancelable: true,
    }))
    await nextTick()
    expect(spy).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it('disabled .dk Enter and Space trigger no navigation and no openFocused()', async () => {
    const wrapper = await mountAppLayout()
    const store = useEmailStore()
    const ui = useUiStore()
    const openSpy = vi.spyOn(store, 'openFocused')
    const composeBefore = ui.composeOpen

    const disabled = wrapper.find('.dk.disabled').element as HTMLElement

    const enter = new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true })
    disabled.dispatchEvent(enter)
    const space = new KeyboardEvent('keydown', { key: ' ', bubbles: true, cancelable: true })
    disabled.dispatchEvent(space)
    await nextTick()

    expect(openSpy).not.toHaveBeenCalled()
    // compose 也不应被 disabled Enter/Space 影响
    expect(ui.composeOpen).toBe(composeBefore)
    // Space 仍必须 preventDefault(防页面滚动)
    expect(space.defaultPrevented).toBe(true)
    expect(enter.defaultPrevented).toBe(true)
    wrapper.unmount()
  })

  it('Compose .dk Enter toggles compose EXACTLY once (no double-fire via global handler)', async () => {
    const wrapper = await mountAppLayout()
    const ui = useUiStore()
    const store = useEmailStore()
    const openSpy = vi.spyOn(store, 'openFocused')
    expect(ui.composeOpen).toBe(false)

    const compose = wrapper.find('.dk-compose').element as HTMLElement
    compose.dispatchEvent(new KeyboardEvent('keydown', {
      key: 'Enter', bubbles: true, cancelable: true,
    }))
    await nextTick()

    // 只被 toggle 一次:false → true
    expect(ui.composeOpen).toBe(true)
    // 全局 Enter handler 未被触发(否则 openFocused 会被叫)
    expect(openSpy).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it('Compose .dk Space toggles compose EXACTLY once and is defaultPrevented', async () => {
    const wrapper = await mountAppLayout()
    const ui = useUiStore()
    expect(ui.composeOpen).toBe(false)

    const compose = wrapper.find('.dk-compose').element as HTMLElement
    const space = new KeyboardEvent('keydown', {
      key: ' ', bubbles: true, cancelable: true,
    })
    compose.dispatchEvent(space)
    await nextTick()

    expect(ui.composeOpen).toBe(true)
    expect(space.defaultPrevented).toBe(true)
    wrapper.unmount()
  })

  it('Space on any .dk item is defaultPrevented (no page scroll)', async () => {
    const wrapper = await mountAppLayout()
    const enabled = wrapper.find('.dk:not(.disabled)').element as HTMLElement
    const evt = new KeyboardEvent('keydown', { key: ' ', bubbles: true, cancelable: true })
    enabled.dispatchEvent(evt)
    expect(evt.defaultPrevented).toBe(true)
    wrapper.unmount()
  })
})
