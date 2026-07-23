import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

const mainCss = readFileSync(resolve(process.cwd(), 'src/assets/main.css'), 'utf8')

function themeToken(theme: 'light' | 'dark', token: string) {
  const selector = new RegExp(`\\[data-theme\\s*=\\s*['"]?${theme}['"]?\\]`, 'g')
  const start = selector.exec(mainCss)?.index
  const nextTheme = start == null ? -1 : mainCss.indexOf('[data-theme=', start + 1)
  const block = start == null ? '' : mainCss.slice(start, nextTheme === -1 ? undefined : nextTheme)
  const value = block.match(new RegExp(`${token}\\s*:\\s*([^;]+);`))?.[1]?.trim()
  if (!value) throw new Error(`Missing ${token} in ${theme} theme`)
  return value
}

describe('c-t-meta semantic token', () => {
  it.each([
    ['light', '#63636e', '#a3a3af'],
    ['dark', '#9c9caf', '#4e4e60'],
  ] as const)('reads the production %s theme token', (theme, expectedMeta, expectedT3) => {
    const meta = themeToken(theme, '--c-t-meta')
    const t3 = themeToken(theme, '--c-t3')

    expect(meta).toBe(expectedMeta)
    expect(t3).toBe(expectedT3)
    expect(meta).not.toBe(t3)
  })
})
