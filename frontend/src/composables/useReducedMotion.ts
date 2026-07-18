/**
 * prefers-reduced-motion 单例入口:
 * - `prefersReducedMotion()`:同步查询当前偏好,SSR/老浏览器无 matchMedia 时视为 false。
 * - `onReducedMotionChange(cb)`:注册偏好变化订阅,返回 unsubscribe。
 *
 * 保持只读一层原生 media query,不缓存状态,组件按需调用即可。
 */

const QUERY = '(prefers-reduced-motion: reduce)'

function mql(): MediaQueryList | null {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return null
  return window.matchMedia(QUERY)
}

export function prefersReducedMotion(): boolean {
  return !!mql()?.matches
}

export function onReducedMotionChange(
  cb: (reduce: boolean) => void,
): () => void {
  const m = mql()
  if (!m) return () => undefined
  const handler = (e: MediaQueryListEvent) => cb(e.matches)
  m.addEventListener('change', handler)
  return () => m.removeEventListener('change', handler)
}
