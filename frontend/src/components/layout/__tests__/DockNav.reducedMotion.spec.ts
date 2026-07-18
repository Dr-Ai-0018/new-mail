import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { createI18n } from 'vue-i18n'

import DockNav from '../DockNav.vue'
import { unregisterScrollContainer, resetVisibility } from '@/composables/useDockScroll'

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
        inbox: 'Inbox', starred: 'Starred', sent: 'Sent', drafts: 'Drafts',
        archive: 'Archive', trash: 'Trash', compose: 'Compose',
        contactsComingSoon: 'Contacts', calendarComingSoon: 'Calendar',
      },
    },
  },
})

/**
 * 用可变布尔控制 prefers-reduced-motion,不真的依赖真实 media query。
 * DockNav.handleMouseMove 会调 window.matchMedia(...).matches。
 */
function stubMatchMedia(reduce: boolean) {
  const impl = (query: string): MediaQueryList => ({
    media: query,
    matches: query.includes('reduce') ? reduce : false,
    onchange: null,
    addListener: vi.fn(),
    removeListener: vi.fn(),
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    dispatchEvent: vi.fn(() => true),
  })
  vi.stubGlobal('matchMedia', impl)
  // happy-dom: window.matchMedia 也要覆盖
  Object.defineProperty(window, 'matchMedia', { configurable: true, value: impl })
}

async function mountDock() {
  const pinia = createPinia()
  setActivePinia(pinia)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:pathMatch(.*)*', component: { template: '<div />' } }],
  })
  await router.push('/mail/inbox')
  await router.isReady()
  return mount(DockNav, { global: { plugins: [pinia, router, i18n] } })
}

describe('DockNav respects prefers-reduced-motion', () => {
  beforeEach(() => {
    localStorage.clear()
    unregisterScrollContainer(null as unknown as HTMLElement)
    resetVisibility()
  })

  afterEach(() => {
    document.body.innerHTML = ''
    vi.unstubAllGlobals()
  })

  it('applies mac-dock hover scale when reduce is false', async () => {
    stubMatchMedia(false)
    const wrapper = await mountDock()
    // 触发 mousemove:预期 .dk-i 被 inline style 撑到 >42px。
    const dock = wrapper.find('.dock').element as HTMLElement
    const rect = dock.getBoundingClientRect()
    dock.dispatchEvent(new MouseEvent('mousemove', {
      clientX: rect.left + rect.width / 2,
      clientY: rect.top + rect.height / 2,
      bubbles: true,
    }))
    const firstIcon = wrapper.find('.dk-i').element as HTMLElement
    // 中心点位置 s=1.5,width 应约 63px(42*1.5)。给个宽区间容错。
    const w = parseFloat(firstIcon.style.width || '0')
    expect(w).toBeGreaterThan(42)
    wrapper.unmount()
  })

  it('skips hover scale entirely when reduce is true', async () => {
    stubMatchMedia(true)
    const wrapper = await mountDock()
    const dock = wrapper.find('.dock').element as HTMLElement
    const rect = dock.getBoundingClientRect()
    dock.dispatchEvent(new MouseEvent('mousemove', {
      clientX: rect.left + rect.width / 2,
      clientY: rect.top + rect.height / 2,
      bubbles: true,
    }))
    const firstIcon = wrapper.find('.dk-i').element as HTMLElement
    // reduce 分支直接 return,没有写 inline style。
    expect(firstIcon.style.width).toBe('')
    expect(firstIcon.style.height).toBe('')
    wrapper.unmount()
  })
})
