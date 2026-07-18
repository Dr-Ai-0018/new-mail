import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { nextTick } from 'vue'
import { createI18n } from 'vue-i18n'

import DockNav from '../DockNav.vue'
import { useUiStore } from '@/stores/ui'
import { useEmailStore } from '@/stores/email'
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
    emailStore.selectedEmail = { id: 'em-new' } as any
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
