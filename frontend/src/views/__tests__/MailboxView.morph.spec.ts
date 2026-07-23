import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { createI18n } from 'vue-i18n'

/**
 * Reduced-motion: 下 openBubbleEmail 不应
 * 等待 350ms morph,而必须立即 fetch,同时 loading-stage 立刻可见。
 * reduce=false 保留原有 350ms + morphRect 的动画时序。
 */

vi.mock('@/composables/useDockScroll', () => ({
  registerScrollContainer: vi.fn(() => vi.fn()),
  unregisterScrollContainer: vi.fn(),
  resetVisibility: vi.fn(),
  useDockScroll: () => ({
    hidden: { value: false },
    registerScrollContainer: vi.fn(() => vi.fn()),
    unregisterScrollContainer: vi.fn(),
    resetVisibility: vi.fn(),
  }),
}))

const getEmailMock = vi.hoisted(() => vi.fn())

vi.mock('@/api/emails', () => ({
  getMailboxes: vi.fn().mockResolvedValue([]),
  listEmails: vi.fn().mockResolvedValue({ emails: [], hasMore: false }),
  getEmail: getEmailMock,
  markRead: vi.fn(),
  markUnread: vi.fn(),
  deleteEmail: vi.fn(),
  starEmail: vi.fn(),
  unstarEmail: vi.fn(),
  archiveEmail: vi.fn(),
  batchEmails: vi.fn(),
  getThread: vi.fn(),
}))

import MailboxView from '@/views/MailboxView.vue'
import { useEmailStore } from '@/stores/email'
import type { EmailSummary } from '@/types'

const i18n = createI18n({ legacy: false, locale: 'en', messages: { en: {} } })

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
  Object.defineProperty(window, 'matchMedia', { configurable: true, value: impl })
}

async function mountView() {
  const pinia = createPinia()
  setActivePinia(pinia)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/mail/:folder', name: 'mail', component: MailboxView },
      { path: '/:pathMatch(.*)*', component: { template: '<div />' } },
    ],
  })
  await router.push('/mail/inbox')
  await router.isReady()
  const wrapper = mount(MailboxView, {
    global: {
      plugins: [pinia, router, i18n],
      stubs: { EmailList: true, EmailDetail: true, CardView: true },
    },
    attachTo: document.body,
  })
  await flushPromises()
  return wrapper
}

describe('MailboxView openBubbleEmail respects prefers-reduced-motion', () => {
  beforeEach(() => {
    localStorage.clear()
    getEmailMock.mockClear()
    // getEmail 一直挂起,让 morphing/loading-stage 保持可见
    getEmailMock.mockImplementation(() => new Promise(() => undefined))
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  })

  afterEach(() => {
    vi.useRealTimers()
    document.body.innerHTML = ''
  })

  it('reduce=true: skips 350ms wait, no morph-overlay, fetches immediately, loading-stage visible', async () => {
    stubMatchMedia(true)
    const wrapper = await mountView()
    const store = useEmailStore()
    store.emails = [{ id: 'em-1', subject: 's', from: [{ email: 'a@x' }], preview: 'p', keywords: {} } satisfies EmailSummary]
    await flushPromises()

    const el = document.createElement('div')
    document.body.appendChild(el)
      // 直接调用 defineExpose 出来的方法
    ;(wrapper.vm as unknown as { openBubbleEmail: (id: string, el?: HTMLElement) => void }).openBubbleEmail('em-1', el)
    await flushPromises()

    // fetch 应立即触发,不需要推进 fake timers
    expect(getEmailMock).toHaveBeenCalledWith('em-1')
    // morph-overlay 未挂载(morphRect === null → v-if 不成立)
    expect(document.querySelector('.morph-overlay')).toBeNull()
    // loading-stage 立即可见(morphing=true, morphRect=null, selectedEmail=null)
    expect(document.querySelector('.loading-stage')).not.toBeNull()

    wrapper.unmount()
  })

  it('reduce=false: preserves 350ms wait, shows morph-overlay first, fetch only after timer', async () => {
    stubMatchMedia(false)
    const wrapper = await mountView()
    const store = useEmailStore()
    store.emails = [{ id: 'em-1', subject: 's', from: [{ email: 'a@x' }], preview: 'p', keywords: {} } satisfies EmailSummary]
    await flushPromises()

    const el = document.createElement('div')
    document.body.appendChild(el)
    ;(wrapper.vm as unknown as { openBubbleEmail: (id: string, el?: HTMLElement) => void }).openBubbleEmail('em-1', el)
    await flushPromises()

    // 立刻:fetch 尚未触发(走 setTimeout(fetch, 350) 分支)
    expect(getEmailMock).not.toHaveBeenCalled()
    // morph-overlay 立即挂载(morphRect 已设)
    expect(document.querySelector('.morph-overlay')).not.toBeNull()

    // 推进 350ms 后 fetch 才被调用
    vi.advanceTimersByTime(360)
    await flushPromises()
    expect(getEmailMock).toHaveBeenCalledWith('em-1')

    wrapper.unmount()
  })
})
