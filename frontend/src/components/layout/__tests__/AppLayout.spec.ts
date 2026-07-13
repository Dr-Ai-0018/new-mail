import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'

vi.mock('@/composables/useAppearancePrefs', () => ({
  useAppearancePrefs: () => ({
    toggleTheme: vi.fn(),
    toggleNavMode: vi.fn(),
  }),
}))

vi.mock('@/composables/useSettings', () => ({
  useSettings: () => ({ settings: { value: { shortcutsEnabled: true } } }),
}))

import AppLayout from '../AppLayout.vue'
import { useUiStore } from '@/stores/ui'

async function mountLayout() {
  const pinia = createPinia()
  setActivePinia(pinia)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:pathMatch(.*)*', component: { template: '<div />' } }],
  })
  await router.push('/mail/inbox')
  await router.isReady()
  return mount(AppLayout, {
    global: {
      plugins: [pinia, router],
      stubs: {
        SidebarNav: true,
        DockNav: true,
        TopBar: true,
        ComposeModal: true,
        UndoSendToast: true,
        CommandPalette: true,
        ShortcutsHelp: true,
      },
    },
  })
}

describe('AppLayout keyboard lifecycle', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    localStorage.clear()
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('ignores IME composition and Alt-modified shortcuts', async () => {
    const wrapper = await mountLayout()
    const ui = useUiStore()
    const composing = new KeyboardEvent('keydown', { key: 'c', bubbles: true })
    Object.defineProperty(composing, 'isComposing', { value: true })

    document.dispatchEvent(composing)
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'c', altKey: true, bubbles: true }))

    expect(ui.composeOpen).toBe(false)
    wrapper.unmount()
  })

  it('clears the pending G-sequence timer on unmount', async () => {
    const wrapper = await mountLayout()

    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'g', bubbles: true }))
    expect(vi.getTimerCount()).toBe(1)

    wrapper.unmount()
    expect(vi.getTimerCount()).toBe(0)
  })
})
