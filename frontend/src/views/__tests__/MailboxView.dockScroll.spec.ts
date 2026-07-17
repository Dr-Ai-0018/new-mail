import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { createI18n } from 'vue-i18n'

const mocks = vi.hoisted(() => {
  const register = vi.fn(() => vi.fn())
  const unregister = vi.fn()
  const reset = vi.fn()
  return { register, unregister, reset }
})

vi.mock('@/composables/useDockScroll', () => ({
  registerScrollContainer: mocks.register,
  unregisterScrollContainer: mocks.unregister,
  resetVisibility: mocks.reset,
  useDockScroll: () => ({
    hidden: { value: false },
    registerScrollContainer: mocks.register,
    unregisterScrollContainer: mocks.unregister,
    resetVisibility: mocks.reset,
  }),
}))

vi.mock('@/api/emails', () => ({
  getMailboxes: vi.fn().mockResolvedValue([]),
  listEmails: vi.fn().mockResolvedValue({ emails: [], hasMore: false }),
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

import MailboxView from '@/views/MailboxView.vue'

const i18n = createI18n({ legacy: false, locale: 'en', messages: { en: {} } })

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
      stubs: {
        EmailList: true,
        EmailDetail: true,
        CardView: true,
      },
    },
    attachTo: document.body,
  })
  await flushPromises()
  return wrapper
}

describe('MailboxView registers .email-stage with useDockScroll', () => {
  beforeEach(() => {
    localStorage.clear()
    mocks.register.mockClear()
    mocks.unregister.mockClear()
    mocks.reset.mockClear()
  })

  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('calls registerScrollContainer with the .email-stage element on mount', async () => {
    const wrapper = await mountView()
    expect(mocks.register).toHaveBeenCalledTimes(1)
    const [el] = mocks.register.mock.calls[0]!
    expect((el as HTMLElement).classList.contains('email-stage')).toBe(true)
    wrapper.unmount()
  })

  it('releases the registration on unmount', async () => {
    const wrapper = await mountView()
    const unregisterHandle = mocks.register.mock.results[0]!.value as ReturnType<typeof vi.fn>
    wrapper.unmount()
    expect(unregisterHandle).toHaveBeenCalled()
  })
})
