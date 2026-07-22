import { onBeforeUnmount, onMounted, watch, nextTick, type Ref } from 'vue'

/**
 * Overlay focus trap:
 *
 * 三个 modal(CommandPalette / ShortcutsHelp / ComposeModal)共用一套 focus
 * 生命周期:打开时进入 initialFocus,内部 Tab/Shift+Tab 循环,关闭时恢复
 * caller;支持多层 topmost 栈。
 *
 * 契约要点(focus behavior contract):
 * - **模块级 focusStack**:每层 modal 一条 `{id, panelEl, previouslyFocused, initialFocus}`,
 *   仅栈顶(最顶层 modal)激活 Tab 循环与 backdrop 交互。
 * - **非栈顶 dialog 用 `inert` 隔离**:每次栈变动后 `syncInertState()` 遍历栈,
 *   非栈顶 panelEl 加 `inert`(阻止鼠标点击/focus/AT),栈顶移除。与已加的
 *   `role="dialog" aria-modal="true"` 语义匹配,避免声明模式化却仍可交互底层。
 * - **identity 删除,非栈顶不 restore**:按 id 精确移除条目;若被移除的是栈顶,
 *   restore previouslyFocused;若不是(比如后台直接改 store 关掉非顶层 modal),
 *   仅清理条目、不动 focus。避免焦点被拽出正在使用的 topmost。
 * - **Zero-focusable 边界**:panel 内无可 focus 元素时,focus panel 本身
 *   (自动为 panelEl 加 tabindex="-1")。
 * - **Cleanup**:onBeforeUnmount 走 identity 删除路径,并卸载 document 监听。
 * - Esc 由 modal 组件自己 `@keydown.esc.stop.prevent` 处理,本 composable 不管;
 *   与 AppLayout 全局 Esc handler 的隔离由 `.stop` 阻断冒泡实现。
 */

interface TrapEntry {
  id: symbol
  panelEl: HTMLElement
  previouslyFocused: HTMLElement | null
  initialFocus?: Ref<HTMLElement | null>
}

const focusStack: TrapEntry[] = []
let documentListenerInstalled = false

const FOCUSABLE_SELECTOR = [
  'a[href]',
  'button',
  'input',
  'select',
  'textarea',
  '[tabindex]',
  'details > summary:first-of-type',
].join(',')

function isVisible(el: HTMLElement): boolean {
  if (el.hidden) return false
  if (el.offsetWidth === 0 && el.offsetHeight === 0 && el.getClientRects().length === 0) return false
  const style = getComputedStyle(el)
  if (style.visibility === 'hidden' || style.display === 'none') return false
  return true
}

function isDisabled(el: HTMLElement): boolean {
  if (el.hasAttribute('disabled')) return true
  if ((el as HTMLInputElement).disabled === true) return true
  return false
}

function getFocusableElements(root: HTMLElement): HTMLElement[] {
  const nodes = Array.from(root.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR))
  return nodes.filter((el) => {
    if (isDisabled(el)) return false
    const ti = el.getAttribute('tabindex')
    if (ti === '-1') return false
    if (!isVisible(el)) return false
    return true
  })
}

function getTopEntry(): TrapEntry | null {
  return focusStack.length > 0 ? (focusStack[focusStack.length - 1] ?? null) : null
}

function focusInitial(entry: TrapEntry) {
  const explicit = entry.initialFocus?.value ?? null
  if (explicit && isVisible(explicit) && !isDisabled(explicit)) {
    explicit.focus()
    return
  }
  const focusables = getFocusableElements(entry.panelEl)
  const firstFocusable = focusables[0]
  if (firstFocusable) {
    firstFocusable.focus()
    return
  }
  // Zero-focusable:focus panel 本身,加 tabindex="-1"。
  if (!entry.panelEl.hasAttribute('tabindex')) {
    entry.panelEl.setAttribute('tabindex', '-1')
  }
  entry.panelEl.focus()
}

function handleDocumentKeydown(e: KeyboardEvent) {
  if (e.key !== 'Tab') return
  const top = getTopEntry()
  if (!top) return
  const focusables = getFocusableElements(top.panelEl)
  const first = focusables[0]
  const last = focusables[focusables.length - 1]
  if (!first || !last) {
    // Zero-focusable:强行把 focus 拉回 panel 本身,阻止 Tab 逃出。
    e.preventDefault()
    top.panelEl.focus()
    return
  }
  const active = document.activeElement as HTMLElement | null
  // 若焦点已经不在 panel 内(比如漂到 body),拉回 first / last。
  const inPanel = active && top.panelEl.contains(active)
  if (!inPanel) {
    e.preventDefault()
    ;(e.shiftKey ? last : first).focus()
    return
  }
  if (e.shiftKey && active === first) {
    e.preventDefault()
    last.focus()
  } else if (!e.shiftKey && active === last) {
    e.preventDefault()
    first.focus()
  }
}

function ensureDocumentListener() {
  if (documentListenerInstalled) return
  document.addEventListener('keydown', handleDocumentKeydown, true)
  documentListenerInstalled = true
}

function maybeRemoveDocumentListener() {
  if (focusStack.length > 0) return
  if (!documentListenerInstalled) return
  document.removeEventListener('keydown', handleDocumentKeydown, true)
  documentListenerInstalled = false
}

function removeEntry(id: symbol): { entry: TrapEntry; wasTop: boolean } | null {
  const idx = focusStack.findIndex((e) => e.id === id)
  if (idx === -1) return null
  const wasTop = idx === focusStack.length - 1
  const removed = focusStack.splice(idx, 1)
  const entry = removed[0]
  if (!entry) return null
  return { entry, wasTop }
}

/**
 * 非栈顶 dialog 隔离:栈顶 panel 移除 inert,其余 panel 加 inert。
 * 每次 push/pop 后调用;`inert` 阻止鼠标、focus、AT 进入非顶层 modal,
 * 与 aria-modal 语义对齐。
 */
function syncInertState() {
  const lastIdx = focusStack.length - 1
  focusStack.forEach((entry, idx) => {
    const shouldInert = idx !== lastIdx
    entry.panelEl.toggleAttribute('inert', shouldInert)
  })
}

function restoreFocus(previouslyFocused: HTMLElement | null) {
  if (!previouslyFocused) {
    document.body.focus()
    return
  }
  if (!document.contains(previouslyFocused)) {
    document.body.focus()
    return
  }
  if (isDisabled(previouslyFocused) || !isVisible(previouslyFocused)) {
    document.body.focus()
    return
  }
  previouslyFocused.focus()
}

export interface UseFocusTrapOptions {
  initialFocus?: Ref<HTMLElement | null>
  /** 为 true 时,即使 isOpenRef=true 也不激活 trap(供 drawer hover 打开使用) */
  disabled?: Ref<boolean>
  /**
   * 为 true 时,unmount 走"不 restore"路径 —— 焦点交给下游(drawer focus 选邮件关抽屉场景,
   * EmailDetail 接管到 .rd-subj)。**只读 flag**;消费后由 caller 通过 onSuppressConsumed
   * 清除,避免粘性泄漏到下次 close。
   */
  suppressRestore?: Ref<boolean>
  /**
   * useFocusTrap unmount 时若 suppressRestore=true 已被消费,调用此回调让 caller 清 flag。
   * drawer focus hardening:粘性 flag 会导致"选信后再点另一封邮件也被
   * 强制聚焦 subj"的泄漏;显式 consume 让状态严格一次性。
   */
  onSuppressConsumed?: () => void
}

export function useFocusTrap(
  panelRef: Ref<HTMLElement | null>,
  isOpenRef: Ref<boolean>,
  options: UseFocusTrapOptions = {},
): void {
  const id = Symbol('focus-trap')

  function mount() {
    const panel = panelRef.value
    if (!panel) return
    // 幂等:若已挂过同 id,不重复挂。
    if (focusStack.some((e) => e.id === id)) return
    const previouslyFocused = document.activeElement as HTMLElement | null
    const entry: TrapEntry = {
      id,
      panelEl: panel,
      previouslyFocused,
      initialFocus: options.initialFocus,
    }
    focusStack.push(entry)
    syncInertState()
    ensureDocumentListener()
    void nextTick(() => {
      // panel 关闭再打开时,栈里可能没有此条目,跳过。
      const current = focusStack.find((e) => e.id === id)
      if (!current) return
      focusInitial(current)
    })
  }

  function unmount() {
    const removed = removeEntry(id)
    if (!removed) return
    // 清理自身 inert(可能残留),再同步全栈状态。
    removed.entry.panelEl.toggleAttribute('inert', false)
    syncInertState()
    const suppress = options.suppressRestore?.value ?? false
    if (removed.wasTop && !suppress) {
      restoreFocus(removed.entry.previouslyFocused)
    }
    if (suppress) {
      // 一次性消费:让 caller 清 flag,避免粘性状态污染下次 close。
      options.onSuppressConsumed?.()
    }
    maybeRemoveDocumentListener()
  }

  // effective open = isOpenRef && !disabled;disabled 由 drawer focus(drawer hover)使用,
  // hover 打开抽屉不激活 trap,让鼠标浏览不抢焦点。
  const effectiveOpen = () => isOpenRef.value && !(options.disabled?.value ?? false)

  // 挂载时如果已 effectiveOpen,立刻 mount;否则只走后续 watch。
  onMounted(() => {
    if (effectiveOpen()) mount()
  })

  watch(
    effectiveOpen,
    (open, prev) => {
      if (open === prev) return
      if (open) mount()
      else unmount()
    },
    { flush: 'post' },
  )

  onBeforeUnmount(unmount)
}
