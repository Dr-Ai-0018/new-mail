import { describe, it, expect, beforeEach, afterEach } from 'vitest'
import { setActivePinia, createPinia } from 'pinia'
import { defineComponent, h, nextTick, ref, computed, watch } from 'vue'
import { mount } from '@vue/test-utils'
import { useUiStore } from '@/stores/ui'
import { useFocusTrap } from '@/composables/useFocusTrap'

/**
 * drawer focus 集成回归:
 *
 * - keyboard / action 意图 open 抽屉 → focus 抢到 .ld-close
 * - hover 意图 open 抽屉 → 不抢焦点(caller 保留)
 * - 抽屉选信 → subj 聚焦、两个 handoff flag 变回 false
 * - **随后非抽屉打开另一封邮件 → subj 不再抢焦点**(核心泄漏回归)
 * - 关抽屉不带 suppress → useFocusTrap 正常 restore caller
 *
 * 用 mini host 组件复现 MailboxView drawer 部分 + EmailDetail subj 部分的 wiring,
 * 避免 mount 完整 MailboxView(依赖 emailStore / router / 气泡舞台等无关组件)。
 */

const DrawerHost = defineComponent({
  setup() {
    const ui = useUiStore()
    const drawerRef = ref<HTMLElement | null>(null)
    const ldCloseRef = ref<HTMLElement | null>(null)
    useFocusTrap(drawerRef, computed(() => ui.listDrawerOpen), {
      initialFocus: ldCloseRef,
      disabled: computed(() => ui.listDrawerFocusIntent === 'hover'),
      suppressRestore: computed(() => ui.suppressNextDrawerRestore),
      onSuppressConsumed: () => { ui.consumeSuppressDrawerRestore() },
    })
    return { ui, drawerRef, ldCloseRef }
  },
  render() {
    if (!this.ui.listDrawerOpen) return null
    return h('div', { ref: 'drawerRef', class: 'list-drawer', 'data-id': 'drawer' }, [
      h('button', { ref: 'ldCloseRef', 'data-id': 'ld-close' }, 'close'),
      h('button', { 'data-id': 'ld-other' }, 'other'),
    ])
  },
})

const DetailHost = defineComponent({
  props: {
    emailId: { type: String, required: true },
  },
  setup() {
    const ui = useUiStore()
    const subjRef = ref<HTMLElement | null>(null)
    watch(subjRef, (el) => {
      if (el && ui.consumeDrawerFocusHandoff()) {
        el.focus()
      }
    })
    return { subjRef }
  },
  render() {
    return h('h1', {
      ref: 'subjRef',
      class: 'rd-subj',
      tabindex: '-1',
    }, `subj ${this.$props.emailId}`)
  },
})

const AppHost = defineComponent({
  props: {
    detailId: { type: String, default: null },
  },
  render() {
    return h('div', [
      h(DrawerHost),
      this.$props.detailId
        ? h(DetailHost, { emailId: this.$props.detailId, key: this.$props.detailId })
        : null,
    ])
  },
})

async function flush() {
  await nextTick()
  await nextTick()
}

describe('ListDrawer focus-intent integration (drawer focus)', () => {
  let caller: HTMLButtonElement

  beforeEach(() => {
    setActivePinia(createPinia())
    caller = document.createElement('button')
    caller.id = 'caller'
    caller.textContent = 'caller'
    document.body.appendChild(caller)
    caller.focus()
  })

  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('keyboard intent open → 焦点抢到 .ld-close', async () => {
    const wrapper = mount(AppHost, { attachTo: document.body })
    const ui = useUiStore()
    ui.openListDrawer('keyboard')
    await flush()
    expect(document.activeElement).toBe(document.querySelector('[data-id="ld-close"]'))
    wrapper.unmount()
  })

  it('action intent open → 焦点抢到 .ld-close', async () => {
    const wrapper = mount(AppHost, { attachTo: document.body })
    const ui = useUiStore()
    ui.openListDrawer('action')
    await flush()
    expect(document.activeElement).toBe(document.querySelector('[data-id="ld-close"]'))
    wrapper.unmount()
  })

  it('hover intent open → 不抢焦点,caller 保留;drawer 已渲染', async () => {
    const wrapper = mount(AppHost, { attachTo: document.body })
    const ui = useUiStore()
    ui.openListDrawer('hover')
    await flush()
    expect(document.activeElement).toBe(caller)
    expect(document.querySelector('[data-id="drawer"]')).not.toBeNull()
    wrapper.unmount()
  })

  it('抽屉选信路径:closeListDrawer({suppressRestore:true}) → subj focus + 两个 flag 消费为 false', async () => {
    const wrapper = mount(AppHost, { attachTo: document.body })
    const ui = useUiStore()
    ui.openListDrawer('keyboard')
    await flush()

    // 模拟 MailboxView selectedEmail watch 的动作
    ui.closeListDrawer({ suppressRestore: true })
    await wrapper.setProps({ detailId: 'e1' })
    await flush()

    const subj = document.querySelector('.rd-subj') as HTMLElement
    expect(document.activeElement).toBe(subj)
    // 两个 flag 都已被消费清零
    expect(ui.suppressNextDrawerRestore).toBe(false)
    expect(ui.pendingDetailFocusHandoff).toBe(false)
    wrapper.unmount()
  })

  it('抽屉选信后不经抽屉直接打开另一封 → 第二封 subj 不再抢焦点(核心泄漏回归)', async () => {
    const wrapper = mount(AppHost, { attachTo: document.body })
    const ui = useUiStore()

    // === Step 1: l 打开抽屉,keyboard intent ===
    ui.openListDrawer('keyboard')
    await flush()
    expect(document.activeElement).toBe(document.querySelector('[data-id="ld-close"]'))

    // === Step 2: 抽屉里选第一封邮件 ===
    ui.closeListDrawer({ suppressRestore: true })
    await wrapper.setProps({ detailId: 'e1' })
    await flush()
    const subj1 = document.querySelector('.rd-subj') as HTMLElement
    expect(document.activeElement).toBe(subj1)

    // === Step 3: 关闭该邮件(detail unmount) ===
    await wrapper.setProps({ detailId: null })
    await flush()
    // 模拟用户点气泡时 focus 在别处(比如气泡自己)
    caller.focus()

    // === Step 4: 不经过抽屉,直接点另一封气泡 ===
    await wrapper.setProps({ detailId: 'e2' })
    await flush()

    // === Step 5: 第二封 subj 不应被 script focus ===
    const subj2 = document.querySelector('.rd-subj') as HTMLElement
    expect(document.activeElement).not.toBe(subj2)
    expect(document.activeElement).toBe(caller)
    // 两个 flag 依然是 false,证明没有粘性泄漏
    expect(ui.suppressNextDrawerRestore).toBe(false)
    expect(ui.pendingDetailFocusHandoff).toBe(false)

    wrapper.unmount()
  })

  it('关抽屉不带 suppress → useFocusTrap 正常 restore caller', async () => {
    const wrapper = mount(AppHost, { attachTo: document.body })
    const ui = useUiStore()
    ui.openListDrawer('keyboard')
    await flush()
    // trap 已抢焦点到 .ld-close
    expect(document.activeElement).toBe(document.querySelector('[data-id="ld-close"]'))

    // Esc / .ld-close click / backdrop click 场景
    ui.closeListDrawer()
    await flush()
    expect(document.activeElement).toBe(caller)

    wrapper.unmount()
  })

  it('hover open 期间选信 → 也走 suppress 路径且不导致下次 detail 泄漏', async () => {
    const wrapper = mount(AppHost, { attachTo: document.body })
    const ui = useUiStore()

    // hover 打开,不抢焦点
    ui.openListDrawer('hover')
    await flush()
    expect(document.activeElement).toBe(caller)
    // hover 时 suppressNextDrawerRestore 不该有残留(状态卫生)
    expect(ui.suppressNextDrawerRestore).toBe(false)

    // 用户从 hover 抽屉里选一封
    ui.closeListDrawer({ suppressRestore: true })
    // hover 关闭后 useFocusTrap 无 entry → suppressNextDrawerRestore 不该被
    // 设为 true(否则会悬空,因为不会有 onSuppressConsumed 被调用)
    expect(ui.suppressNextDrawerRestore).toBe(false)
    // pendingDetailFocusHandoff 仍需要设,由 EmailDetail 消费
    expect(ui.pendingDetailFocusHandoff).toBe(true)

    await wrapper.setProps({ detailId: 'e1' })
    await flush()
    // subj 接管
    expect(document.activeElement).toBe(document.querySelector('.rd-subj'))
    // Detail 消费后 flag 为 false
    expect(ui.pendingDetailFocusHandoff).toBe(false)
    // suppressNextDrawerRestore 全程保持 false
    expect(ui.suppressNextDrawerRestore).toBe(false)

    // 关邮件再直接点另一封
    await wrapper.setProps({ detailId: null })
    await flush()
    caller.focus()
    await wrapper.setProps({ detailId: 'e2' })
    await flush()
    // 第二封 subj 不应抢焦点
    expect(document.activeElement).toBe(caller)

    wrapper.unmount()
  })
})
