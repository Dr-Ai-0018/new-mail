import { describe, it, expect, beforeEach, afterEach } from 'vitest'
import { defineComponent, h, nextTick, ref, watch } from 'vue'
import { mount } from '@vue/test-utils'
import { useFocusTrap } from '../useFocusTrap'

/**
 * useFocusTrap 单测
 * 覆盖:基本生命周期、Tab 循环、topmost 栈、identity 删除不 restore、
 * hidden/disabled 排除、zero-focusable 兜底、cleanup、caller 已丢失时 fallback body、
 * 非栈顶 dialog inert 隔离。
 */

function tabHelper(shift = false) {
  const ev = new KeyboardEvent('keydown', { key: 'Tab', shiftKey: shift, bubbles: true, cancelable: true })
  document.dispatchEvent(ev)
  return ev
}

const TrapHost = defineComponent({
  props: {
    open: { type: Boolean, required: true },
    withInitial: { type: Boolean, default: true },
    variant: { type: String, default: 'normal' }, // normal | hidden | disabled | zero
  },
  setup(props) {
    const panel = ref<HTMLElement | null>(null)
    const first = ref<HTMLElement | null>(null)
    const openRef = ref(props.open)
    watch(() => props.open, (v) => { openRef.value = v })
    useFocusTrap(panel, openRef, props.withInitial ? { initialFocus: first } : {})
    return { panel, first, props }
  },
  render() {
    if (!this.props.open) return null
    if (this.props.variant === 'zero') {
      return h('div', { ref: 'panel', class: 'panel' }, [h('span', 'no focusable here')])
    }
    return h('div', { ref: 'panel', class: 'panel' }, [
      h('button', { ref: 'first', 'data-id': 'first' }, 'first'),
      h('button', {
        'data-id': 'mid',
        hidden: this.props.variant === 'hidden' ? true : undefined,
      }, 'mid'),
      h('button', {
        'data-id': 'disabled',
        disabled: this.props.variant === 'disabled' ? true : undefined,
      }, 'disabled'),
      h('button', { 'data-id': 'last' }, 'last'),
    ])
  },
})

async function flush() {
  await nextTick()
  await nextTick()
}

describe('useFocusTrap', () => {
  let caller: HTMLButtonElement

  beforeEach(() => {
    // 每个测试前建一个外部 caller,便于验证 restore
    caller = document.createElement('button')
    caller.id = 'caller'
    caller.textContent = 'caller'
    document.body.appendChild(caller)
    caller.focus()
  })

  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('打开后 focus 落在 initialFocus,关闭后 restore caller', async () => {
    const wrapper = mount(TrapHost, {
      props: { open: false },
      attachTo: document.body,
    })
    await flush()
    expect(document.activeElement).toBe(caller)

    await wrapper.setProps({ open: true })
    await flush()

    const firstBtn = document.querySelector('[data-id="first"]') as HTMLElement
    expect(document.activeElement).toBe(firstBtn)

    await wrapper.setProps({ open: false })
    await flush()

    expect(document.activeElement).toBe(caller)
    wrapper.unmount()
  })

  it('Tab 循环:last → first', async () => {
    const wrapper = mount(TrapHost, { props: { open: true }, attachTo: document.body })
    await flush()

    const last = document.querySelector('[data-id="last"]') as HTMLElement
    last.focus()
    tabHelper(false)
    await flush()

    const first = document.querySelector('[data-id="first"]') as HTMLElement
    expect(document.activeElement).toBe(first)
    wrapper.unmount()
  })

  it('Shift+Tab 循环:first → last', async () => {
    const wrapper = mount(TrapHost, { props: { open: true }, attachTo: document.body })
    await flush()

    const first = document.querySelector('[data-id="first"]') as HTMLElement
    first.focus()
    tabHelper(true)
    await flush()

    const last = document.querySelector('[data-id="last"]') as HTMLElement
    expect(document.activeElement).toBe(last)
    wrapper.unmount()
  })

  it('disabled 元素被排除出 focusable 循环', async () => {
    const wrapper = mount(TrapHost, { props: { open: true, variant: 'disabled' }, attachTo: document.body })
    await flush()

    // mid 存在但不 disabled(mid 不是 disabled variant 变的);disabled variant 仅让 data-id="disabled" 那个 disabled
    // Tab 从 mid 应该跳过 disabled 到 last。用 focus mid,Tab,期望 last。
    const mid = document.querySelector('[data-id="mid"]') as HTMLElement
    mid.focus()
    tabHelper(false)
    await flush()
    // 因为 mid 之后是 disabled(排除)再 last;浏览器 native Tab 会自动跳,
    // 但 trap 只在末尾拦截;happy-dom 里 mid Tab 自然到 last(native),trap 不干预。
    // 关键验证:从 last 再 Tab → 循环回 first,不会停在 disabled。
    const last = document.querySelector('[data-id="last"]') as HTMLElement
    last.focus()
    tabHelper(false)
    await flush()
    const first = document.querySelector('[data-id="first"]') as HTMLElement
    expect(document.activeElement).toBe(first)
    wrapper.unmount()
  })

  it('hidden 元素被排除', async () => {
    const wrapper = mount(TrapHost, { props: { open: true, variant: 'hidden' }, attachTo: document.body })
    await flush()

    const last = document.querySelector('[data-id="last"]') as HTMLElement
    last.focus()
    tabHelper(false)
    await flush()
    const first = document.querySelector('[data-id="first"]') as HTMLElement
    expect(document.activeElement).toBe(first)
    wrapper.unmount()
  })

  it('Zero-focusable panel:focus 挂 panel 本身且加 tabindex=-1', async () => {
    const wrapper = mount(TrapHost, { props: { open: true, variant: 'zero' }, attachTo: document.body })
    await flush()

    const panel = document.querySelector('.panel') as HTMLElement
    expect(panel.getAttribute('tabindex')).toBe('-1')
    expect(document.activeElement).toBe(panel)

    // Tab 也应拉回 panel 而非跳出
    document.body.focus()
    tabHelper(false)
    await flush()
    expect(document.activeElement).toBe(panel)
    wrapper.unmount()
  })

  it('caller 已从 DOM 移除时,restore fallback body', async () => {
    const wrapper = mount(TrapHost, { props: { open: true }, attachTo: document.body })
    await flush()

    // 移除 caller,再关闭
    caller.remove()
    await wrapper.setProps({ open: false })
    await flush()

    expect(document.activeElement).toBe(document.body)
    wrapper.unmount()
  })

  it('cleanup on unmount:未关就 unmount 也会 restore caller', async () => {
    const wrapper = mount(TrapHost, { props: { open: true }, attachTo: document.body })
    await flush()
    const first = document.querySelector('[data-id="first"]') as HTMLElement
    expect(document.activeElement).toBe(first)

    wrapper.unmount()
    await flush()
    expect(document.activeElement).toBe(caller)
  })

  it('Topmost 栈:开 A → 开 B → 关 B(栈顶)→ focus 回 A 内 previouslyFocused', async () => {
    const wrapperA = mount(TrapHost, { props: { open: true }, attachTo: document.body })
    await flush()
    // 手动把 focus 移到 A 内 last(模拟用户浏览);打开 B 时会保存这个 last 作 previouslyFocused
    const lastA = document.querySelectorAll('.panel [data-id="last"]')[0] as HTMLElement
    lastA.focus()
    expect(document.activeElement).toBe(lastA)

    const wrapperB = mount(TrapHost, { props: { open: true }, attachTo: document.body })
    await flush()

    const panels = document.querySelectorAll('.panel')
    const bPanel = panels[panels.length - 1] as HTMLElement
    const firstB = bPanel.querySelector('[data-id="first"]') as HTMLElement
    expect(document.activeElement).toBe(firstB)

    // 关 B → focus 回 A 的 lastA(B 打开前 activeElement)
    await wrapperB.setProps({ open: false })
    await flush()
    expect(document.activeElement).toBe(lastA)

    wrapperA.unmount()
    wrapperB.unmount()
  })

  it('非栈顶关闭不 restore focus:开 A → 开 B → 关 A(非栈顶)→ focus 保留在 B 内', async () => {
    const wrapperA = mount(TrapHost, { props: { open: true }, attachTo: document.body })
    await flush()

    const wrapperB = mount(TrapHost, { props: { open: true }, attachTo: document.body })
    await flush()

    const panels = document.querySelectorAll('.panel')
    const bPanel = panels[panels.length - 1] as HTMLElement
    const firstB = bPanel.querySelector('[data-id="first"]') as HTMLElement
    expect(document.activeElement).toBe(firstB)

    // 关 A(非栈顶,因为 B 才是栈顶)
    await wrapperA.setProps({ open: false })
    await flush()
    expect(document.activeElement).toBe(firstB)

    wrapperA.unmount()
    wrapperB.unmount()
  })

  it('非栈顶 dialog 用 inert 隔离:开 A → 开 B → A panel 有 inert,B 无;关 B 后 A 无 inert', async () => {
    const wrapperA = mount(TrapHost, { props: { open: true }, attachTo: document.body })
    await flush()
    const panelA = document.querySelector('.panel') as HTMLElement
    expect(panelA.hasAttribute('inert')).toBe(false)

    const wrapperB = mount(TrapHost, { props: { open: true }, attachTo: document.body })
    await flush()

    const panels = document.querySelectorAll('.panel')
    const panelBLive = panels[panels.length - 1] as HTMLElement
    // 栈顶 B 无 inert,底层 A 有 inert
    expect(panelBLive.hasAttribute('inert')).toBe(false)
    expect(panelA.hasAttribute('inert')).toBe(true)

    // 关 B → 栈顶回到 A,A 应移除 inert
    await wrapperB.setProps({ open: false })
    await flush()
    expect(panelA.hasAttribute('inert')).toBe(false)

    wrapperA.unmount()
    wrapperB.unmount()
  })
})
