import { ref } from 'vue'

/**
 * Dock 滚动感知控制器(S18 F1):
 *
 * 单例 composable，负责监听 Dock 唯一响应的主阅读滚动容器。
 * 由 MailboxView 注册 `.email-stage`；DockNav 消费 `hidden` 状态并
 * 在切换邮件/邮箱/nav-mode/overlay 时调用 `resetVisibility()`。
 *
 * 契约要点：
 * - 只订阅当前注册的容器，不再监听全局 document scroll。
 *   → 侧栏、列表抽屉、命令面板等的滚动不会污染 Dock 状态。
 * - `lastScrollTop` 在 register/resetVisibility 时按当前容器的
 *   `scrollTop` 建立基线；第一次真实滚动即可参与方向判定,
 *   不再"首帧只校准"。
 * - rAF 节流合并同一帧内的多次 scroll;事件时刻同步捕获 `scrollTop`,
 *   避免 rAF 触发前的中间样本被丢弃(体现在快速惯性滚动的方向判定)。
 * - 边界值：接近顶部一律 visible；负值/回弹容忍 6px 门限。
 * - 卸载时移除 listener、取消 rAF；不留下重复订阅。
 */

const HIDE_THRESHOLD = 6
const SHOW_THRESHOLD = 6
const TOP_ZONE = 40

const hidden = ref(false)

let activeEl: HTMLElement | null = null
let listener: ((e: Event) => void) | null = null
let scrollRaf = 0
let lastScrollTop = 0
// scroll 事件到 rAF 之间容器可能被再次滚动,rAF 里再取 scrollTop 会丢中间样本。
// 事件时刻同步捕获首样本,rAF 里优先取最新值,兜底用首样本。
let pendingCur: number | null = null

function detachActive() {
  if (activeEl && listener) {
    activeEl.removeEventListener('scroll', listener)
  }
  if (scrollRaf) {
    cancelAnimationFrame(scrollRaf)
    scrollRaf = 0
  }
  activeEl = null
  listener = null
  lastScrollTop = 0
  pendingCur = null
}

function handleScroll(e: Event) {
  const el = e.currentTarget as HTMLElement | null
  if (!el || el !== activeEl) return
  const cur = el.scrollTop
  // 事件时刻同步捕获首样本;同一帧后续事件不覆盖(避免大幅 dy 被压平成 0)。
  if (pendingCur === null) pendingCur = cur
  if (scrollRaf) return
  scrollRaf = requestAnimationFrame(() => {
    scrollRaf = 0
    // 优先用同一帧内最新的 scrollTop,兜底再取事件时刻捕获值。
    const latest = activeEl ? activeEl.scrollTop : (pendingCur ?? 0)
    pendingCur = null
    const prev = lastScrollTop
    lastScrollTop = Math.max(0, latest)
    // 靠近顶部一律显示。
    if (latest < TOP_ZONE) {
      hidden.value = false
      return
    }
    const dy = latest - prev
    if (dy > HIDE_THRESHOLD) hidden.value = true
    else if (dy < -SHOW_THRESHOLD) hidden.value = false
  })
}

/**
 * 注册主阅读滚动容器。传 null / 相同容器时无副作用。
 * 返回一次性的 unregister 句柄，便于组件在 onUnmounted 里调用。
 */
export function registerScrollContainer(el: HTMLElement | null): () => void {
  if (el === activeEl) return () => unregisterScrollContainer(el)
  detachActive()
  if (el) {
    activeEl = el
    // 基线直接对齐当前 scrollTop;第一次滚动即可参与方向判定。
    lastScrollTop = Math.max(0, el.scrollTop || 0)
    hidden.value = false
    listener = handleScroll
    el.addEventListener('scroll', listener, { passive: true })
  }
  return () => unregisterScrollContainer(el)
}

export function unregisterScrollContainer(el: HTMLElement | null) {
  if (el && el !== activeEl) return
  detachActive()
  hidden.value = false
}

/**
 * 强制 Dock 回到可见基态。切邮件/邮箱/folder/nav-mode 时调用。
 * 直接按当前容器的 scrollTop 重新对齐基线;下一次真实滚动即可参与方向判定,
 * 而不会"首帧只校准、不隐藏"。
 */
export function resetVisibility() {
  hidden.value = false
  if (activeEl) {
    lastScrollTop = Math.max(0, activeEl.scrollTop || 0)
  }
  pendingCur = null
}

export function useDockScroll() {
  return {
    hidden,
    registerScrollContainer,
    unregisterScrollContainer,
    resetVisibility,
  }
}
