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
 * 用可变布尔控制 prefers-reduced-motion。除固定 matches 值外,还允许
 * 通过 mqlChangeHandlers 收集到的 change 回调手动触发 false↔true 的转换,
 * 用来测试 DockNav 在偏好从 false → true 切换时能否立即复位 inline scale
 * (而非等到 mouseleave)。
 */
interface MotionStub {
  set(reduce: boolean): void
  fire(reduce: boolean): void
}

function stubMatchMedia(initial: boolean): MotionStub {
  const state = { matches: initial }
  const handlers = new Set<(e: MediaQueryListEvent) => void>()
  const impl = (query: string): MediaQueryList => ({
    media: query,
    get matches() { return query.includes('reduce') ? state.matches : false },
    onchange: null,
    addListener: vi.fn(),
    removeListener: vi.fn(),
    addEventListener: vi.fn((_type: string, cb: (e: MediaQueryListEvent) => void) => {
      handlers.add(cb)
    }),
    removeEventListener: vi.fn((_type: string, cb: (e: MediaQueryListEvent) => void) => {
      handlers.delete(cb)
    }),
    dispatchEvent: vi.fn(() => true),
  })
  vi.stubGlobal('matchMedia', impl)
  Object.defineProperty(window, 'matchMedia', { configurable: true, value: impl })
  return {
    set(reduce: boolean) { state.matches = reduce },
    fire(reduce: boolean) {
      state.matches = reduce
      handlers.forEach((h) => h({ matches: reduce } as MediaQueryListEvent))
    },
  }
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

  it('does not write inline scale to disabled .dk items and clears any residual', async () => {
    stubMatchMedia(false)
    const wrapper = await mountDock()
    const disabled = wrapper.find('.dk.disabled')
    expect(disabled.exists()).toBe(true)
    const disabledIcon = disabled.find('.dk-i').element as HTMLElement
    // Seed residual inline sizes (as if left over from a previous run before disable)
    disabledIcon.style.width = '55px'
    disabledIcon.style.height = '55px'
    disabledIcon.style.borderRadius = '15px'
    const disabledSvg = disabled.find('.dk-icon').element as HTMLElement
    disabledSvg.style.width = '30px'

    // Trigger mousemove at the disabled item's own center
    const rect = (disabled.element as HTMLElement).getBoundingClientRect()
    const dock = wrapper.find('.dock').element as HTMLElement
    dock.dispatchEvent(new MouseEvent('mousemove', {
      clientX: rect.left + rect.width / 2,
      clientY: rect.top + rect.height / 2,
      bubbles: true,
    }))

    // Residual must be wiped; nothing new written to disabled item
    expect(disabledIcon.style.width).toBe('')
    expect(disabledIcon.style.height).toBe('')
    expect(disabledIcon.style.borderRadius).toBe('')
    expect(disabledSvg.style.width).toBe('')
    wrapper.unmount()
  })

  it('adjacent enabled .dk items still receive mac-scale even while a disabled item is skipped', async () => {
    stubMatchMedia(false)
    const wrapper = await mountDock()
    const enabledDks = wrapper.findAll('.dk:not(.disabled):not(.dk-compose)')
    expect(enabledDks.length).toBeGreaterThan(0)
    // Pick inbox (usually first)
    const inbox = enabledDks[0]!
    const inboxIcon = inbox.find('.dk-i').element as HTMLElement
    const inboxRect = (inbox.element as HTMLElement).getBoundingClientRect()

    const dock = wrapper.find('.dock').element as HTMLElement
    dock.dispatchEvent(new MouseEvent('mousemove', {
      clientX: inboxRect.left + inboxRect.width / 2,
      clientY: inboxRect.top + inboxRect.height / 2,
      bubbles: true,
    }))

    const w = parseFloat(inboxIcon.style.width || '0')
    expect(w).toBeGreaterThan(42)
    wrapper.unmount()
  })

  it('resets inline scale immediately when reduce flips false → true (no mouseleave)', async () => {
    const motion = stubMatchMedia(false)
    const wrapper = await mountDock()
    const dock = wrapper.find('.dock').element as HTMLElement
    const rect = dock.getBoundingClientRect()

    // 用户 hover 到 dock 中心,inline scale 被写入
    dock.dispatchEvent(new MouseEvent('mousemove', {
      clientX: rect.left + rect.width / 2,
      clientY: rect.top + rect.height / 2,
      bubbles: true,
    }))
    const firstIcon = wrapper.find('.dk-i').element as HTMLElement
    expect(parseFloat(firstIcon.style.width || '0')).toBeGreaterThan(42)
    expect(firstIcon.style.borderRadius).not.toBe('')
    const firstSvg = wrapper.find('.dk-icon').element as HTMLElement
    expect(firstSvg.style.width).not.toBe('')

    // 鼠标不动,系统切换到 reduce=true
    motion.fire(true)
    await wrapper.vm.$nextTick()

    // width/height/radius/svg 尺寸都必须已被复位
    expect(firstIcon.style.width).toBe('')
    expect(firstIcon.style.height).toBe('')
    expect(firstIcon.style.borderRadius).toBe('')
    expect(firstSvg.style.width).toBe('')
    expect(firstSvg.style.height).toBe('')

    wrapper.unmount()
  })
})
