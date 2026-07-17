import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import {
  registerScrollContainer,
  unregisterScrollContainer,
  resetVisibility,
  useDockScroll,
} from '@/composables/useDockScroll'

const HIDE_STEP = 20 // > 6px 门限,足以触发 hidden

/** 触发一次 scroll 并 flush rAF。 */
function fireScroll(el: HTMLElement, top: number) {
  Object.defineProperty(el, 'scrollTop', { configurable: true, value: top })
  el.dispatchEvent(new Event('scroll'))
  // 快进 rAF
  vi.advanceTimersByTime(20)
}

function makeContainer(): HTMLElement {
  const div = document.createElement('div')
  document.body.appendChild(div)
  return div
}

describe('useDockScroll', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    // 每次 test 清空注册状态
    unregisterScrollContainer(null as unknown as HTMLElement)
    resetVisibility()
    // hidden state
    const { hidden } = useDockScroll()
    hidden.value = false
    // rAF 模拟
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

  it('hides on scroll-down and shows on scroll-up within the registered container', () => {
    const el = makeContainer()
    registerScrollContainer(el)
    const { hidden } = useDockScroll()

    // 初始基线 100(离顶部 > TOP_ZONE 40,首次事件仅做 baseline 校准,不变 hidden)
    fireScroll(el, 100)
    expect(hidden.value).toBe(false)

    // 下滚 100 -> 200 → hidden
    fireScroll(el, 200)
    expect(hidden.value).toBe(true)

    // 上滚 200 -> 150 → visible
    fireScroll(el, 150)
    expect(hidden.value).toBe(false)
  })

  it('ignores scroll events from other containers (Sidebar/list-drawer isolation)', () => {
    const stage = makeContainer()
    const sidebar = makeContainer()
    registerScrollContainer(stage)
    const { hidden } = useDockScroll()

    // 基线
    fireScroll(stage, 100)
    expect(hidden.value).toBe(false)

    // 侧栏滚动:因为不是活跃容器,DockScroll 无回调,状态不变。
    fireScroll(sidebar, 400)
    fireScroll(sidebar, 800)
    expect(hidden.value).toBe(false)
  })

  it('near top always forces visible even after a hide', () => {
    const el = makeContainer()
    registerScrollContainer(el)
    const { hidden } = useDockScroll()

    fireScroll(el, 200)
    fireScroll(el, 400)
    expect(hidden.value).toBe(true)

    // 回到顶部区(< 40)
    fireScroll(el, 10)
    expect(hidden.value).toBe(false)
  })

  it('resetVisibility() restores dock and rebaselines against current scrollTop', () => {
    const el = makeContainer()
    registerScrollContainer(el)
    const { hidden } = useDockScroll()

    fireScroll(el, 100)
    fireScroll(el, 400)
    expect(hidden.value).toBe(true)

    // 模拟切邮件:强制回可见并重新校准
    resetVisibility()
    expect(hidden.value).toBe(false)

    // 之后的第一次事件仍然是 baseline(即使当前 scrollTop=400),不会误判为大幅下滚
    fireScroll(el, 400)
    expect(hidden.value).toBe(false)

    // 真正的下滚才应该 hide
    fireScroll(el, 500)
    expect(hidden.value).toBe(true)
  })

  it('registering a new container detaches the old listener and resets baseline', () => {
    const a = makeContainer()
    const b = makeContainer()
    registerScrollContainer(a)
    const { hidden } = useDockScroll()

    fireScroll(a, 100)
    fireScroll(a, 400)
    expect(hidden.value).toBe(true)

    // 切到新容器
    registerScrollContainer(b)
    expect(hidden.value).toBe(false)

    // 旧容器再发滚动,不应该影响 hidden
    fireScroll(a, 800)
    expect(hidden.value).toBe(false)
  })

  it('unregister detaches all listeners and forces visible', () => {
    const el = makeContainer()
    registerScrollContainer(el)
    const { hidden } = useDockScroll()

    fireScroll(el, 100)
    fireScroll(el, 400)
    expect(hidden.value).toBe(true)

    unregisterScrollContainer(el)
    expect(hidden.value).toBe(false)

    // 卸载后再滚动不应回调(hidden 不改)
    fireScroll(el, 800)
    expect(hidden.value).toBe(false)
  })
})
