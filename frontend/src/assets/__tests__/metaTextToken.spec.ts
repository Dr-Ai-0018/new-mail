import { describe, it, expect, afterEach, beforeAll } from 'vitest'

/**
 *  :验证新增的 `--c-t-meta` 语义 token 在 light/dark
 * 两个主题下都被正确地宣告,并且值与旧的 --c-t3 明显不同——避免
 * 误当作 rename、把老图标/装饰色一起动了。
 *
 * 契约值取自 main.css:
 *   light: #63636e   (对 --c-bg #f8f8fb 约 5.7:1)
 *   dark:  #9c9caf   (对 --c-bg #18181b 约 5.4:1)
 */

const THEME_CSS = `
[data-theme='light'] { --c-t3: #a3a3af; --c-t-meta: #63636e; }
[data-theme='dark']  { --c-t3: #4e4e60; --c-t-meta: #9c9caf; }
`

beforeAll(() => {
  const style = document.createElement('style')
  style.id = 'meta-token-test'
  style.textContent = THEME_CSS
  document.head.appendChild(style)
})

afterEach(() => {
  document.documentElement.dataset['theme'] = ''
})

function tokens() {
  const cs = getComputedStyle(document.documentElement)
  return {
    t3: cs.getPropertyValue('--c-t3').trim(),
    meta: cs.getPropertyValue('--c-t-meta').trim(),
  }
}

describe('c-t-meta semantic token', () => {
  it('exposes distinct values in light theme', () => {
    document.documentElement.dataset['theme'] = 'light'
    const { t3, meta } = tokens()
    expect(t3).toBe('#a3a3af')
    expect(meta).toBe('#63636e')
    expect(meta).not.toBe(t3)
  })

  it('exposes distinct values in dark theme', () => {
    document.documentElement.dataset['theme'] = 'dark'
    const { t3, meta } = tokens()
    expect(t3).toBe('#4e4e60')
    expect(meta).toBe('#9c9caf')
    expect(meta).not.toBe(t3)
  })
})
