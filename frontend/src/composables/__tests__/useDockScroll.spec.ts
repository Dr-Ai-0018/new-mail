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
    // 显式先把容器 scrollTop 摆到 100(避免 register 时基线是 0 → 首次滚 200 就 hide)
    Object.defineProperty(el, 'scrollTop', { configurable: true, value: 100 })
    registerScrollContainer(el)
    const { hidden } = useDockScroll()

    // 下滚 100 -> 200 → hidden(相对 register 时基线的方向判定立即生效)
    fireScroll(el, 200)
    expect(hidden.value).toBe(true)

    // 上滚 200 -> 150 → visible
    fireScroll(el, 150)
    expect(hidden.value).toBe(false)
  })

  it('ignores scroll events from other containers (Sidebar/list-drawer isolation)', () => {
    const stage = makeContainer()
    const sidebar = makeContainer()
    Object.defineProperty(stage, 'scrollTop', { configurable: true, value: 100 })
    registerScrollContainer(stage)
    const { hidden } = useDockScroll()
    expect(hidden.value).toBe(false)

    // 侧栏滚动:因为不是活跃容器,DockScroll 无回调,状态不变。
    fireScroll(sidebar, 400)
    fireScroll(sidebar, 800)
    expect(hidden.value).toBe(false)
  })

  it('near top always forces visible even after a hide', () => {
    const el = makeContainer()
    Object.defineProperty(el, 'scrollTop', { configurable: true, value: 50 })
    registerScrollContainer(el)
    const { hidden } = useDockScroll()

    // 从 50 下滚到 200 → hide
    fireScroll(el, 200)
    fireScroll(el, 400)
    expect(hidden.value).toBe(true)

    // 回到顶部区(< 40)
    fireScroll(el, 10)
    expect(hidden.value).toBe(false)
  })

  it('resetVisibility() restores dock and rebaselines to current scrollTop', () => {
    const el = makeContainer()
    Object.defineProperty(el, 'scrollTop', { configurable: true, value: 50 })
    registerScrollContainer(el)
    const { hidden } = useDockScroll()

    fireScroll(el, 200)
    fireScroll(el, 400)
    expect(hidden.value).toBe(true)

    // 模拟切邮件:强制回可见并把基线对齐到当前 scrollTop=400
    resetVisibility()
    expect(hidden.value).toBe(false)

    // 若停留在 400 不动(dy=0),不改变 hidden
    fireScroll(el, 400)
    expect(hidden.value).toBe(false)

    // 从新基线 400 真正下滚 → hide 立即生效(不再有"首帧只校准"的迟滞)
    fireScroll(el, 500)
    expect(hidden.value).toBe(true)
  })

  it('registering a new container detaches the old listener and resets baseline', () => {
    const a = makeContainer()
    const b = makeContainer()
    Object.defineProperty(a, 'scrollTop', { configurable: true, value: 50 })
    registerScrollContainer(a)
    const { hidden } = useDockScroll()

    fireScroll(a, 200)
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
    Object.defineProperty(el, 'scrollTop', { configurable: true, value: 50 })
    registerScrollContainer(el)
    const { hidden } = useDockScroll()

    fireScroll(el, 200)
    fireScroll(el, 400)
    expect(hidden.value).toBe(true)

    unregisterScrollContainer(el)
    expect(hidden.value).toBe(false)

    // 卸载后再滚动不应回调(hidden 不改)
    fireScroll(el, 800)
    expect(hidden.value).toBe(false)
  })
})
