import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'

/**
 * modal focus Esc 收口证明测试:
 * 每个 modal 自己 `@keydown.esc.stop.prevent`,Esc 事件不冒泡到 document /
 * AppLayout 的全局 keydown handler。AppLayout closeAllOverlays 一锅关的
 * 分支不会因 modal 内 Esc 被触发。
 *
 * 契约:
 * - 三个 modal(CommandPalette / ShortcutsHelp / ComposeModal)各自拦截 Esc
 *   → 关闭自己 + preventDefault + stopPropagation
 * - 顶层 document listener(模拟 AppLayout 全局 keydown)不应收到该 Esc
 * - 只关 topmost 一层;栈式打开多个 modal 时,第一次 Esc 只关最顶层
 */

vi.mock('@/api/emails', () => ({ searchEmails: vi.fn(), saveDraft: vi.fn(), sendEmail: vi.fn() }))
vi.mock('@/api/users', () => ({}))
vi.mock('@/composables/useAppearancePrefs', () => ({
  useAppearancePrefs: () => ({ toggleTheme: vi.fn(), toggleNavMode: vi.fn() }),
}))
vi.mock('@/composables/useToast', () => ({
  useToast: () => ({ info: vi.fn(), error: vi.fn(), success: vi.fn() }),
}))
vi.mock('dompurify', () => ({ default: { sanitize: (s: string) => s } }))

import CommandPalette from '../CommandPalette.vue'
import ShortcutsHelp from '../ShortcutsHelp.vue'
import ComposeModal from '@/components/email/ComposeModal.vue'
import { useUiStore } from '@/stores/ui'

// RichTextEditor stub 需要提供 isEmpty/getText,ComposeModal.close() 会调
const RichTextEditorStub = {
  template: '<div class="rte-stub"></div>',
  methods: {
    isEmpty() { return true },
    getText() { return '' },
    setContent() {},
  },
}

async function makeRouter() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:pathMatch(.*)*', component: { template: '<div />' } }],
  })
  await router.push('/mail/inbox')
  await router.isReady()
  return router
}

async function mountWithRouter<T>(
  component: T,
  opts: { pinia?: ReturnType<typeof createPinia>; extraStubs?: Record<string, unknown> } = {},
) {
  const pinia = opts.pinia ?? createPinia()
  setActivePinia(pinia)
  const router = await makeRouter()
  return mount(component as never, {
    global: {
      plugins: [pinia, router],
      stubs: {
        Teleport: true,
        Transition: false,
        RichTextEditor: RichTextEditorStub,
        ...(opts.extraStubs ?? {}),
      },
    },
    attachTo: document.body,
  })
}

function esc(target: Element) {
  const ev = new KeyboardEvent('keydown', {
    key: 'Escape',
    bubbles: true,
    cancelable: true,
  })
  target.dispatchEvent(ev)
  return ev
}

describe('Overlay Esc 收口', () => {
  let docSpy: ReturnType<typeof vi.fn>

  beforeEach(() => {
    docSpy = vi.fn()
    // 模拟 AppLayout 全局 keydown handler
    document.addEventListener('keydown', docSpy)
    localStorage.clear()
  })

  afterEach(() => {
    document.removeEventListener('keydown', docSpy)
    document.body.innerHTML = ''
  })

  it('CommandPalette Esc 只关自己,不冒泡到 document', async () => {
    const wrapper = await mountWithRouter(CommandPalette)
    useUiStore().commandPaletteOpen = true
    await nextTick()
    await flushPromises()

    const box = document.querySelector('.cmd-box') as HTMLElement
    expect(box).toBeTruthy()

    esc(box)
    await nextTick()

    expect(useUiStore().commandPaletteOpen).toBe(false)
    // document listener 一次都不该被触发(stop.prevent)
    expect(docSpy).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it('ShortcutsHelp Esc 只关自己,不冒泡到 document', async () => {
    const wrapper = await mountWithRouter(ShortcutsHelp)
    useUiStore().shortcutsHelpOpen = true
    await nextTick()
    await flushPromises()

    const panel = document.querySelector('.sh-panel') as HTMLElement
    expect(panel).toBeTruthy()

    esc(panel)
    await nextTick()

    expect(useUiStore().shortcutsHelpOpen).toBe(false)
    expect(docSpy).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it('ComposeModal Esc 只关自己,不冒泡到 document', async () => {
    const wrapper = await mountWithRouter(ComposeModal)
    useUiStore().composeOpen = true
    await nextTick()
    await flushPromises()

    const modal = document.querySelector('.compose-modal') as HTMLElement
    expect(modal).toBeTruthy()

    esc(modal)
    await nextTick()

    expect(useUiStore().composeOpen).toBe(false)
    expect(docSpy).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it('多层 modal:CommandPalette 先开,Esc 只关 topmost,底层保持打开', async () => {
    // 共享同一 pinia,两个 modal 才读写同一个 uiStore
    const pinia = createPinia()

    // 先挂 Compose(底层)
    const composeWrapper = await mountWithRouter(ComposeModal, { pinia })
    useUiStore().composeOpen = true
    await nextTick()
    await flushPromises()
    expect(document.querySelector('.compose-modal')).toBeTruthy()

    // 再挂 CommandPalette(top)
    const paletteWrapper = await mountWithRouter(CommandPalette, { pinia })
    useUiStore().commandPaletteOpen = true
    await nextTick()
    await flushPromises()

    const cmdBox = document.querySelector('.cmd-box') as HTMLElement
    expect(cmdBox).toBeTruthy()
    esc(cmdBox)
    await nextTick()

    // Palette 关闭,Compose 保持打开
    expect(useUiStore().commandPaletteOpen).toBe(false)
    expect(useUiStore().composeOpen).toBe(true)
    // document 未收到 Esc(palette 的 stop.prevent 阻断)
    expect(docSpy).not.toHaveBeenCalled()

    composeWrapper.unmount()
    paletteWrapper.unmount()
  })
})
