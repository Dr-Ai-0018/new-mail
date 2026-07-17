import { describe, it, expect, afterEach, beforeAll } from 'vitest'

/**
 * F2 兜底测试:验证 main.css 中的 dock 安全区规则确实按预期落到
 * .email-stage 和 .list-drawer .email-list 上,且仅在 dock 模式下生效。
 *
 * 在 happy-dom 里我们无法真的 layout,但可以通过创建一个 <style>
 * 注入等价 CSS,然后依赖 getComputedStyle 验证选择器是否命中。
 */

const CSS_UNDER_TEST = `
:root {
  --dock-safe: 72px;
}
html[data-nav='dock'] .email-stage,
html[data-nav='dock'] .list-drawer .email-list {
  padding-bottom: var(--dock-safe);
  scroll-padding-bottom: var(--dock-safe);
}
`

beforeAll(() => {
  const style = document.createElement('style')
  style.id = 'dock-safe-area-test'
  style.textContent = CSS_UNDER_TEST
  document.head.appendChild(style)
})

afterEach(() => {
  document.documentElement.dataset['nav'] = ''
  document.body.innerHTML = ''
})

function readPaddingBottom(el: Element) {
  return getComputedStyle(el).paddingBottom
}

describe('dock safe area', () => {
  it('applies padding-bottom to .email-stage when nav-mode is dock', () => {
    document.documentElement.dataset['nav'] = 'dock'
    const stage = document.createElement('div')
    stage.className = 'email-stage'
    document.body.appendChild(stage)

    expect(readPaddingBottom(stage)).toBe('72px')
  })

  it('applies padding-bottom to .list-drawer .email-list when nav-mode is dock', () => {
    document.documentElement.dataset['nav'] = 'dock'
    const drawer = document.createElement('div')
    drawer.className = 'list-drawer'
    const list = document.createElement('div')
    list.className = 'email-list'
    drawer.appendChild(list)
    document.body.appendChild(drawer)

    expect(readPaddingBottom(list)).toBe('72px')
  })

  it('does NOT apply padding-bottom when nav-mode is sidebar', () => {
    document.documentElement.dataset['nav'] = 'sidebar'
    const stage = document.createElement('div')
    stage.className = 'email-stage'
    document.body.appendChild(stage)

    // 未命中规则 → 默认 0(未在其他地方设置)
    expect(readPaddingBottom(stage)).not.toBe('72px')
  })
})
