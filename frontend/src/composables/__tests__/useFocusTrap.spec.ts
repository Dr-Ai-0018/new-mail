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
    // normal | zero | edge-disabled(last disabled)| edge-hidden(first hidden)
    variant: { type: String, default: 'normal' },
    /** drawer focus:trap disabled(hover-open 场景),trap 不 mount */
    disabled: { type: Boolean, default: false },
    /** drawer focus:关闭时 suppress restore(选邮件关抽屉场景) */
    suppress: { type: Boolean, default: false },
  },
  setup(props) {
    const panel = ref<HTMLElement | null>(null)
    const first = ref<HTMLElement | null>(null)
    const openRef = ref(props.open)
    const disabledRef = ref(props.disabled)
    const suppressRef = ref(props.suppress)
    watch(() => props.open, (v) => { openRef.value = v })
    watch(() => props.disabled, (v) => { disabledRef.value = v })
    watch(() => props.suppress, (v) => { suppressRef.value = v })
    useFocusTrap(panel, openRef, {
      initialFocus: props.withInitial ? first : undefined,
      disabled: disabledRef,
      suppressRestore: suppressRef,
    })
    return { panel, first, props }
  },
  render() {
    if (!this.props.open) return null
    if (this.props.variant === 'zero') {
      return h('div', { ref: 'panel', class: 'panel' }, [h('span', 'no focusable here')])
    }
    // 3 个可 focus 按钮:first / mid / last;edge variant 让边界元素被 hidden/disabled
    // 排除,从而验证 Tab/Shift+Tab 真的跳到相邻 enabled 元素(而不是回到自己)。
    return h('div', { ref: 'panel', class: 'panel' }, [
      h('button', {
        ref: 'first',
        'data-id': 'first',
        hidden: this.props.variant === 'edge-hidden' ? true : undefined,
      }, 'first'),
      h('button', { 'data-id': 'mid' }, 'mid'),
      h('button', {
        'data-id': 'last',
        disabled: this.props.variant === 'edge-disabled' ? true : undefined,
      }, 'last'),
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

  it('disabled 边界元素被排除:last disabled → Shift+Tab from first 落到 mid;Tab from mid 循环到 first', async () => {
    const wrapper = mount(TrapHost, { props: { open: true, variant: 'edge-disabled' }, attachTo: document.body })
    await flush()

    const first = document.querySelector('[data-id="first"]') as HTMLElement
    const mid = document.querySelector('[data-id="mid"]') as HTMLElement
    const last = document.querySelector('[data-id="last"]') as HTMLElement
    expect((last as HTMLButtonElement).disabled).toBe(true)

    // Shift+Tab from first:应落到 mid(disabled last 被排除,mid 成为循环的"last enabled")
    first.focus()
    tabHelper(true)
    await flush()
    expect(document.activeElement).toBe(mid)

    // Tab from mid:mid 是最后一个 enabled focusable → 循环回 first(不到 disabled last)
    mid.focus()
    tabHelper(false)
    await flush()
    expect(document.activeElement).toBe(first)

    wrapper.unmount()
  })

  it('hidden 边界元素被排除:first hidden → Tab from last 落到 mid;Shift+Tab from mid 循环到 last', async () => {
    const wrapper = mount(TrapHost, { props: { open: true, variant: 'edge-hidden' }, attachTo: document.body })
    await flush()

    const first = document.querySelector('[data-id="first"]') as HTMLElement
    const mid = document.querySelector('[data-id="mid"]') as HTMLElement
    const last = document.querySelector('[data-id="last"]') as HTMLElement
    expect(first.hasAttribute('hidden')).toBe(true)

    // Tab from last:应落到 mid(hidden first 被排除,mid 成为循环的"first enabled")
    last.focus()
    tabHelper(false)
    await flush()
    expect(document.activeElement).toBe(mid)

    // Shift+Tab from mid:mid 是第一个 enabled focusable → 循环回 last(不到 hidden first)
    mid.focus()
    tabHelper(true)
    await flush()
    expect(document.activeElement).toBe(last)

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

  it('disabled=true 时 trap 不激活:open 但焦点保留 caller,无 inert,无 tabindex 兜底', async () => {
    const wrapper = mount(TrapHost, {
      props: { open: true, disabled: true },
      attachTo: document.body,
    })
    await flush()
    // caller 依然是 activeElement,initialFocus 未被移入
    expect(document.activeElement).toBe(caller)
    const panel = document.querySelector('.panel') as HTMLElement
    expect(panel.hasAttribute('inert')).toBe(false)
    // panel 未被兜底 tabindex(zero-focusable 分支不该被走)
    expect(panel.hasAttribute('tabindex')).toBe(false)

    // 动态解除 disabled → 应即时抢焦点到 first
    await wrapper.setProps({ disabled: false })
    await flush()
    const first = document.querySelector('[data-id="first"]') as HTMLElement
    expect(document.activeElement).toBe(first)

    wrapper.unmount()
  })

  it('suppressRestore=true 时关闭不 restore caller:焦点保留在原处', async () => {
    const wrapper = mount(TrapHost, {
      props: { open: true, suppress: true },
      attachTo: document.body,
    })
    await flush()
    const first = document.querySelector('[data-id="first"]') as HTMLElement
    expect(document.activeElement).toBe(first)

    // 关闭 → useFocusTrap 读到 suppressRestore=true,跳过 restore
    // caller focused 状态本已被 initial focus 抢走,不再回来
    await wrapper.setProps({ open: false })
    await flush()
    // caller 依然在 DOM,但焦点没回来(浏览器把 focus 交给 body 因为原 first 已卸载)
    expect(document.activeElement).not.toBe(caller)
    wrapper.unmount()
  })

  it('suppressRestore 消费触发 onSuppressConsumed 回调(drawer focus hardening)', async () => {
    const consumed: number[] = []
    const openRef = ref(true)
    const suppressRef = ref(true)
    const CBHost = defineComponent({
      setup() {
        const panel = ref<HTMLElement | null>(null)
        useFocusTrap(panel, openRef, {
          suppressRestore: suppressRef,
          onSuppressConsumed: () => { consumed.push(1) },
        })
        return () => openRef.value
          ? h('div', {
              ref: (el) => { panel.value = el as HTMLElement | null },
              class: 'panel',
            }, [h('button', { 'data-id': 'first' }, 'first')])
          : null
      },
    })
    const wrapper = mount(CBHost, { attachTo: document.body })
    await flush()
    expect(consumed.length).toBe(0)

    // 关闭 → useFocusTrap 消费 suppress → 回调触发一次
    openRef.value = false
    await flush()
    expect(consumed.length).toBe(1)

    // 若 caller 在回调里清 flag(模拟),二次开关不会再触发消费回调
    suppressRef.value = false
    openRef.value = true
    await flush()
    openRef.value = false
    await flush()
    expect(consumed.length).toBe(1)  // 依然 1,未再消费

    wrapper.unmount()
  })

  it('suppressRestore=false(默认)时关闭正常 restore caller', async () => {
    const wrapper = mount(TrapHost, {
      props: { open: true },
      attachTo: document.body,
    })
    await flush()
    await wrapper.setProps({ open: false })
    await flush()
    expect(document.activeElement).toBe(caller)
    wrapper.unmount()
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
