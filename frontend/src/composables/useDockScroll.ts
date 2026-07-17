import { ref } from 'vue'

/**
 * Dock 滚动感知控制器(S18 F1 修复):
 *
 * 单例 composable，负责监听 Dock 唯一响应的主阅读滚动容器。
 * 由 MailboxView 注册 `.email-stage`；DockNav 消费 `hidden` 状态并
 * 在切换邮件/邮箱/nav-mode/overlay 时调用 `resetVisibility()`。
 *
 * 契约要点：
 * - 只订阅当前注册的容器，不再监听全局 document scroll。
 *   → 侧栏、列表抽屉、命令面板等的滚动不会污染 Dock 状态。
 * - 每个容器有独立的 `lastScrollTop`，容器切换或注销时清零，
 *   避免复用旧值造成第一帧的假方向。
 * - rAF 节流，与旧实现一致。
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
let pendingReset = false
// 关键:scroll 事件到 rAF 之间容器可能已被再次滚动,rAF 里再取 scrollTop 会丢中间样本。
// 我们改为在事件时刻同步捕获 scrollTop,rAF 只负责节流合并。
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
  pendingReset = false
  pendingCur = null
}

function handleScroll(e: Event) {
  const el = e.currentTarget as HTMLElement | null
  if (!el || el !== activeEl) return
  const cur = el.scrollTop
  // 首帧同步消费 pendingReset:如果 reset 后紧接一批滚动都在同一 rAF 内被合并,
  // 后续 rAF 里只能读到最后一个 scrollTop,方向就丢了。把基线在事件时刻立刻建立。
  if (pendingReset) {
    pendingReset = false
    lastScrollTop = Math.max(0, cur)
    hidden.value = false
    return
  }
  // 事件时刻同步捕获 scrollTop 交给 rAF;后续同一帧内的写入不会覆盖首个样本
  // (仅当 pendingCur 尚未被 rAF 消费时保持首样本,不覆盖)。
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
    lastScrollTop = Math.max(0, el.scrollTop || 0)
    pendingReset = true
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
 * 会在下一次 scroll 事件时按当前 scrollTop 重新对齐 lastScrollTop，
 * 避免"停留在旧容器 800px、注册新容器又是 0"这类情况被算作大幅上滚。
 */
export function resetVisibility() {
  hidden.value = false
  if (activeEl) {
    lastScrollTop = Math.max(0, activeEl.scrollTop || 0)
  }
  pendingReset = true
}

export function useDockScroll() {
  return {
    hidden,
    registerScrollContainer,
    unregisterScrollContainer,
    resetVisibility,
  }
}
