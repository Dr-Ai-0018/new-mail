import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'

vi.mock('@/api/emails', () => ({ searchEmails: vi.fn() }))
vi.mock('@/composables/useAppearancePrefs', () => ({
  useAppearancePrefs: () => ({ toggleTheme: vi.fn(), toggleNavMode: vi.fn() }),
}))

import * as emailApi from '@/api/emails'
import CommandPalette from '../CommandPalette.vue'
import { useUiStore } from '@/stores/ui'
import type { EmailSummary } from '@/types'

type SearchResult = Awaited<ReturnType<typeof emailApi.searchEmails>>

function searchResult(id: string, subject: string): SearchResult {
  return {
    emails: [{ id, subject, from: [] } as EmailSummary],
    total: 1,
  }
}

async function mountPalette() {
  const pinia = createPinia()
  setActivePinia(pinia)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:pathMatch(.*)*', component: { template: '<div />' } }],
  })
  await router.push('/mail/inbox')
  await router.isReady()
  const wrapper = mount(CommandPalette, {
    global: {
      plugins: [pinia, router],
      stubs: { Teleport: true, Transition: false },
    },
  })
  useUiStore().commandPaletteOpen = true
  await nextTick()
  return wrapper
}

describe('CommandPalette async search lifecycle', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    vi.clearAllMocks()
    localStorage.clear()
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('keeps the newest search result when older requests finish later', async () => {
    let resolveFirst!: (value: SearchResult) => void
    let resolveSecond!: (value: SearchResult) => void
    vi.mocked(emailApi.searchEmails)
      .mockImplementationOnce(() => new Promise((resolve) => { resolveFirst = resolve }))
      .mockImplementationOnce(() => new Promise((resolve) => { resolveSecond = resolve }))
    const wrapper = await mountPalette()
    const input = wrapper.get('input')

    await input.setValue('ab')
    vi.advanceTimersByTime(300)
    await input.setValue('abc')
    vi.advanceTimersByTime(300)

    resolveSecond(searchResult('new', 'Newest result'))
    await flushPromises()
    expect(wrapper.text()).toContain('Newest result')

    resolveFirst(searchResult('old', 'Stale result'))
    await flushPromises()
    expect(wrapper.text()).toContain('Newest result')
    expect(wrapper.text()).not.toContain('Stale result')
    wrapper.unmount()
  })

  it('cancels a pending debounce when unmounted', async () => {
    const wrapper = await mountPalette()

    await wrapper.get('input').setValue('later')
    wrapper.unmount()
    vi.advanceTimersByTime(300)

    expect(emailApi.searchEmails).not.toHaveBeenCalled()
  })
})
