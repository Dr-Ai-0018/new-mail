import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { nextTick } from 'vue'
import { createI18n } from 'vue-i18n'

import DockNav from '../DockNav.vue'
import * as emailApi from '@/api/emails'
import { useUiStore } from '@/stores/ui'
import { useEmailStore } from '@/stores/email'
import type { EmailDetail } from '@/types'
import {
  registerScrollContainer,
  unregisterScrollContainer,
  resetVisibility,
  useDockScroll,
} from '@/composables/useDockScroll'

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

const i18n = createI18n({
  legacy: false,
  locale: 'en',
  messages: {
    en: {
      nav: {
        inbox: 'Inbox',
        starred: 'Starred',
        sent: 'Sent',
        drafts: 'Drafts',
        archive: 'Archive',
        trash: 'Trash',
        compose: 'Compose',
        contactsComingSoon: 'Contacts',
        calendarComingSoon: 'Calendar',
      },
    },
  },
})

async function mountDock() {
  const pinia = createPinia()
  setActivePinia(pinia)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:pathMatch(.*)*', component: { template: '<div />' } }],
  })
  await router.push('/mail/inbox')
  await router.isReady()
  const wrapper = mount(DockNav, {
    global: { plugins: [pinia, router, i18n] },
  })
  return { wrapper, router }
}

function makeContainer() {
  const div = document.createElement('div')
  document.body.appendChild(div)
  return div
}

function fireScroll(el: HTMLElement, top: number) {
  Object.defineProperty(el, 'scrollTop', { configurable: true, value: top })
  el.dispatchEvent(new Event('scroll'))
  vi.advanceTimersByTime(20)
}

/** 以给定 scrollTop 为基线注册容器,避免默认 0 造成的首次 hide 假阳性。 */
function registerWithBaseline(el: HTMLElement, baseline: number) {
  Object.defineProperty(el, 'scrollTop', { configurable: true, value: baseline })
  registerScrollContainer(el)
}

describe('DockNav visibility state', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.useFakeTimers()
    unregisterScrollContainer(null as unknown as HTMLElement)
    resetVisibility()
    vi.stubGlobal(
      'requestAnimationFrame',
      (cb: FrameRequestCallback) => setTimeout(() => cb(performance.now()), 0) as unknown as number,
    )
    vi.stubGlobal('cancelAnimationFrame', (id: number) => clearTimeout(id))
  })

  afterEach(() => {
    document.body.innerHTML = ''
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('renders only when nav-mode is dock', async () => {
    const { wrapper } = await mountDock()
    const ui = useUiStore()
    expect(wrapper.find('.dock-wrap').exists()).toBe(true)

    ui.navMode = 'sidebar'
    await nextTick()
    expect(wrapper.find('.dock-wrap').exists()).toBe(false)
  })

  it('exposes standard keyboard button semantics on .dk items', async () => {
    const { wrapper } = await mountDock()
    const dks = wrapper.findAll('.dk')
    expect(dks.length).toBeGreaterThan(0)
    // 每个 .dk 都应有 role=button + aria-label
    dks.forEach((d) => {
      const el = d.element as HTMLElement
      expect(el.getAttribute('role')).toBe('button')
      expect(el.getAttribute('aria-label')).toBeTruthy()
    })
    // enabled 项 tabindex=0,disabled 项 tabindex=-1 且 aria-disabled=true
    const enabled = wrapper.findAll('.dk:not(.disabled)')
    enabled.forEach((d) => {
      expect((d.element as HTMLElement).getAttribute('tabindex')).toBe('0')
    })
    const disabled = wrapper.findAll('.dk.disabled')
    disabled.forEach((d) => {
      const el = d.element as HTMLElement
      expect(el.getAttribute('tabindex')).toBe('-1')
      expect(el.getAttribute('aria-disabled')).toBe('true')
    })
  })

  it('triggers navigation on Enter and Space (space preventDefault, disabled ignored)', async () => {
    const { wrapper } = await mountDock()
    const ui = useUiStore()
    const emailStore = useEmailStore()
    // Compose 项没有 role/mailbox,单独用 ui.composeOpen 观察
    // 先测 disabled 项:Contacts 是 disabled
    const disabled = wrapper.find('.dk.disabled').element as HTMLElement
    const beforeCompose = ui.composeOpen
    disabled.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }))
    await nextTick()
    // Enter 打在 disabled 上不应触发任何 nav / compose
    expect(ui.composeOpen).toBe(beforeCompose)

    // Compose 项(第一个 .dk-compose): Space 应打开写信,且 preventDefault
    const compose = wrapper.find('.dk-compose').element as HTMLElement
    const spaceEvt = new KeyboardEvent('keydown', { key: ' ', bubbles: true, cancelable: true })
    compose.dispatchEvent(spaceEvt)
    await nextTick()
    expect(spaceEvt.defaultPrevented).toBe(true)
    expect(ui.composeOpen).toBe(true)

    // 关掉,再用 Enter 触发
    ui.composeOpen = false
    const enterEvt = new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true })
    compose.dispatchEvent(enterEvt)
    await nextTick()
    expect(enterEvt.defaultPrevented).toBe(true)
    expect(ui.composeOpen).toBe(true)

    void emailStore // avoid unused
  })

  it('keeps the route in sync when dock navigation changes folders', async () => {
    const { wrapper, router } = await mountDock()
    const emailStore = useEmailStore()
    const ui = useUiStore()
    emailStore.mailboxes = [
      { id: 'mb-inbox', name: 'Inbox', role: 'inbox' },
      { id: 'mb-trash', name: 'Trash', role: 'trash' },
    ]
    vi.mocked(emailApi.listEmails).mockResolvedValue({ emails: [], total: 0 })

    await wrapper.find('[aria-label="Trash"]').trigger('click')
    await vi.waitFor(() => {
      expect(router.currentRoute.value.path).toBe('/mail/trash')
    })

    expect(emailStore.currentMailboxId).toBe('mb-trash')
    expect(ui.listDrawerOpen).toBe(true)
  })

  it('reflects hidden state driven by the registered main scroll container only', async () => {
    const { wrapper } = await mountDock()
    const stage = makeContainer()
    registerWithBaseline(stage, 100)
    await nextTick()
    expect(wrapper.find('.dock-wrap').classes()).not.toContain('scroll-hidden')

    // 下滚 → hide(从基线 100 → 400,dy=300)
    fireScroll(stage, 400)
    await nextTick()
    expect(wrapper.find('.dock-wrap').classes()).toContain('scroll-hidden')

    // 上滚 → show
    fireScroll(stage, 200)
    await nextTick()
    expect(wrapper.find('.dock-wrap').classes()).not.toContain('scroll-hidden')
  })

  it('is not affected by sidebar / drawer scroll events', async () => {
    const { wrapper } = await mountDock()
    const stage = makeContainer()
    const sidebar = makeContainer()
    const drawer = makeContainer()
    registerWithBaseline(stage, 50)

    // 大幅滚动 sidebar / drawer,不影响 dock
    fireScroll(sidebar, 400)
    fireScroll(sidebar, 800)
    fireScroll(drawer, 400)
    fireScroll(drawer, 800)
    await nextTick()

    expect(wrapper.find('.dock-wrap').classes()).not.toContain('scroll-hidden')
  })

  it('resets to visible when the selected email changes', async () => {
    const { wrapper } = await mountDock()
    const emailStore = useEmailStore()
    const stage = makeContainer()
    registerWithBaseline(stage, 50)

    // 从基线 50 下滚到 400 → hide
    fireScroll(stage, 400)
    await nextTick()
    expect(wrapper.find('.dock-wrap').classes()).toContain('scroll-hidden')

    // 切邮件 → 由 watch resetSignal 触发 resetVisibility
    emailStore.selectedEmail = { id: 'em-new' } as EmailDetail
    await nextTick()
    expect(wrapper.find('.dock-wrap').classes()).not.toContain('scroll-hidden')
  })

  it('resets to visible when the current mailbox changes', async () => {
    const { wrapper } = await mountDock()
    const emailStore = useEmailStore()
    const stage = makeContainer()
    registerWithBaseline(stage, 50)

    // 从基线 50 下滚到 400 → hide
    fireScroll(stage, 400)
    await nextTick()
    expect(wrapper.find('.dock-wrap').classes()).toContain('scroll-hidden')

    emailStore.currentMailboxId = 'mb-2'
    await nextTick()
    expect(wrapper.find('.dock-wrap').classes()).not.toContain('scroll-hidden')
  })

  it('resets to visible when the list drawer opens/closes', async () => {
    const { wrapper } = await mountDock()
    const ui = useUiStore()
    const stage = makeContainer()
    registerWithBaseline(stage, 50)

    // 从基线 50 下滚到 400 → hide
    fireScroll(stage, 400)
    await nextTick()
    expect(wrapper.find('.dock-wrap').classes()).toContain('scroll-hidden')

    ui.listDrawerOpen = true
    await nextTick()
    expect(wrapper.find('.dock-wrap').classes()).not.toContain('scroll-hidden')
  })

  it('resets to visible when the command palette opens', async () => {
    const { wrapper } = await mountDock()
    const ui = useUiStore()
    const stage = makeContainer()
    registerWithBaseline(stage, 50)

    // 从基线 50 下滚到 400 → hide
    fireScroll(stage, 400)
    await nextTick()
    expect(wrapper.find('.dock-wrap').classes()).toContain('scroll-hidden')

    ui.commandPaletteOpen = true
    await nextTick()
    expect(wrapper.find('.dock-wrap').classes()).not.toContain('scroll-hidden')
  })

  it('does not leak listeners after unmount (unregister clears state)', async () => {
    const { wrapper } = await mountDock()
    const stage = makeContainer()
    registerWithBaseline(stage, 50)

    // 从基线 50 下滚到 400 → hide
    fireScroll(stage, 400)
    await nextTick()
    expect(wrapper.find('.dock-wrap').classes()).toContain('scroll-hidden')

    wrapper.unmount()
    // 组件卸载后仍在(需 unregisterScrollContainer 才能真正切断)
    // 但 DockNav.onUnmounted 已把 hidden 复位。
    const { hidden } = useDockScroll()
    expect(hidden.value).toBe(false)

    // 显式注销容器
    unregisterScrollContainer(stage)
    // 之后再滚动无 listener,状态保持
    fireScroll(stage, 900)
    expect(hidden.value).toBe(false)
  })
})
