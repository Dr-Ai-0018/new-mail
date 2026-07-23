import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'

import EmailList from '../EmailList.vue'
import { useEmailStore } from '@/stores/email'
import type { EmailSummary } from '@/types'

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

const emails: EmailSummary[] = [
  {
    id: 'em-1', subject: 'a', from: [{ email: 'a@x' }],
    receivedAt: new Date().toISOString(), preview: 'x', keywords: { '$seen': true },
  },
  {
    id: 'em-2', subject: 'b', from: [{ email: 'b@x' }],
    receivedAt: new Date().toISOString(), preview: 'y', keywords: { '$seen': true },
  },
  {
    id: 'em-3', subject: 'c', from: [{ email: 'c@x' }],
    receivedAt: new Date().toISOString(), preview: 'z', keywords: { '$seen': true },
  },
]

async function mountWithStore() {
  setActivePinia(createPinia())
  const wrapper = mount(EmailList, { attachTo: document.body })
  const store = useEmailStore()
  store.emails = emails
  await wrapper.vm.$nextTick()
  return { wrapper, store }
}

describe('EmailList scroll behavior respects prefers-reduced-motion', () => {
  const originalScrollIntoView = Element.prototype.scrollIntoView
  const captured: Array<ScrollIntoViewOptions | boolean | undefined> = []

  beforeEach(() => {
    captured.length = 0
    Element.prototype.scrollIntoView = function (arg?: ScrollIntoViewOptions | boolean) {
      captured.push(arg)
    } as typeof Element.prototype.scrollIntoView
  })

  afterEach(() => {
    Element.prototype.scrollIntoView = originalScrollIntoView
    document.body.innerHTML = ''
  })

  it("uses behavior 'smooth' when reduce is false", async () => {
    stubMatchMedia(false)
    const { wrapper, store } = await mountWithStore()
    store.focusedIndex = 1
    await flushPromises()
    const last = captured[captured.length - 1] as ScrollIntoViewOptions
    expect(last?.behavior).toBe('smooth')
    wrapper.unmount()
  })

  it("uses behavior 'auto' when reduce is true", async () => {
    stubMatchMedia(true)
    const { wrapper, store } = await mountWithStore()
    store.focusedIndex = 2
    await flushPromises()
    const last = captured[captured.length - 1] as ScrollIntoViewOptions
    expect(last?.behavior).toBe('auto')
    wrapper.unmount()
  })
})
