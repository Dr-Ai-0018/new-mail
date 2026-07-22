import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'

vi.mock('@/composables/useAppearancePrefs', () => ({
  useAppearancePrefs: () => ({
    toggleTheme: vi.fn(),
    toggleNavMode: vi.fn(),
  }),
}))

vi.mock('@/composables/useSettings', () => ({
  useSettings: () => ({ settings: { value: { shortcutsEnabled: true } } }),
}))

import AppLayout from '../AppLayout.vue'
import { useUiStore } from '@/stores/ui'
import { useEmailStore } from '@/stores/email'
import { useAuthStore } from '@/stores/auth'

/**
 * Reply-all (`a` key) 单测(CC-only,)
 *
 * 验证 AppLayout keydown handler 里 reply-all 的正确 CC 分流:
 * - to = 原 from
 * - cc = 原 to + 原 cc,滤掉 case-insensitive 自己 + 已在新 to 的地址 + dedupe
 *
 * 修正历史 bug:原实现把 from+to+cc 一股脑塞进 to,现在正确分流。
 */

async function mountLayoutOn(path = '/mail/inbox') {
  const pinia = createPinia()
  setActivePinia(pinia)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:pathMatch(.*)*', component: { template: '<div />' } }],
  })
  await router.push(path)
  await router.isReady()
  return mount(AppLayout, {
    global: {
      plugins: [pinia, router],
      stubs: {
        SidebarNav: true,
        DockNav: true,
        TopBar: true,
        ComposeModal: true,
        UndoSendToast: true,
        CommandPalette: true,
        ShortcutsHelp: true,
      },
    },
  })
}

function pressA() {
  document.dispatchEvent(new KeyboardEvent('keydown', { key: 'a', bubbles: true }))
}

function setUser(email: string) {
  const auth = useAuthStore()
  auth.user = {
    id: 1,
    username: 'me',
    email,
    display_name: 'Me',
    is_active: true,
    is_admin: false,
  }
}

function setSelectedEmail(email: {
  id: string
  subject?: string
  from?: Array<{ email: string; name?: string }>
  to?: Array<{ email: string; name?: string }>
  cc?: Array<{ email: string; name?: string }>
  textBody?: string
}) {
  const emailStore = useEmailStore()
  // selectedEmail 是 email store 的 ref;直接 assign(测试语境,绕过类型)
  ;(emailStore as unknown as { selectedEmail: unknown }).selectedEmail = email
}

describe('AppLayout reply-all (CC-only)', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  it('原始邮件有 to+cc → 新 to=from,新 cc=原 to+cc(排除自己)', async () => {
    await mountLayoutOn()
    setUser('me@example.com')
    setSelectedEmail({
      id: 'e1',
      subject: 'Hello',
      from: [{ email: 'alice@example.com' }],
      to: [{ email: 'me@example.com' }, { email: 'bob@example.com' }],
      cc: [{ email: 'carol@example.com' }],
      textBody: 'body',
    })
    pressA()
    const ui = useUiStore()
    expect(ui.composeOpen).toBe(true)
    expect(ui.composePrefill?.to).toBe('alice@example.com')
    // me 被排除;bob(原 to)、carol(原 cc)保留
    expect(ui.composePrefill?.cc).toBe('bob@example.com, carol@example.com')
    expect(ui.composePrefill?.subject).toBe('Re: Hello')
    expect(ui.composePrefill?.inReplyToId).toBe('e1')
  })

  it('case-insensitive 排除自己:Me@Example.COM 与 me@example.com 视为同一', async () => {
    await mountLayoutOn()
    setUser('Me@Example.COM')
    setSelectedEmail({
      id: 'e2',
      subject: 'Casing',
      from: [{ email: 'alice@example.com' }],
      to: [{ email: 'ME@example.com' }, { email: 'bob@example.com' }],
      cc: [{ email: 'Me@EXAMPLE.com' }, { email: 'dave@example.com' }],
      textBody: '',
    })
    pressA()
    const ui = useUiStore()
    // 所有 me* 变体均被排除,只剩 bob + dave
    expect(ui.composePrefill?.cc).toBe('bob@example.com, dave@example.com')
  })

  it('排除已在新 to 里的地址(即使 to 与自己无关)', async () => {
    await mountLayoutOn()
    setUser('me@example.com')
    setSelectedEmail({
      id: 'e3',
      subject: 'Dup with to',
      from: [{ email: 'alice@example.com' }],
      // 原 to 里有 alice(与 from 相同),应从 cc 排除避免重复
      to: [{ email: 'ALICE@example.com' }, { email: 'bob@example.com' }],
      cc: [{ email: 'alice@example.com' }, { email: 'carol@example.com' }],
      textBody: '',
    })
    pressA()
    const ui = useUiStore()
    expect(ui.composePrefill?.to).toBe('alice@example.com')
    // alice 已在新 to(case-insensitive)→ 从 cc 排除;bob + carol 保留
    expect(ui.composePrefill?.cc).toBe('bob@example.com, carol@example.com')
  })

  it('dedupe:同一邮箱在原 to/cc 多次出现,只保留一份', async () => {
    await mountLayoutOn()
    setUser('me@example.com')
    setSelectedEmail({
      id: 'e4',
      subject: 'Dupes',
      from: [{ email: 'alice@example.com' }],
      to: [
        { email: 'bob@example.com' },
        { email: 'Bob@Example.com' }, // 重复(case)
        { email: 'carol@example.com' },
      ],
      cc: [
        { email: 'CAROL@example.com' }, // 重复
        { email: 'dave@example.com' },
        { email: 'dave@example.com' }, // 重复
      ],
      textBody: '',
    })
    pressA()
    const ui = useUiStore()
    // bob 一份、carol 一份、dave 一份(保留首次出现的原大小写)
    expect(ui.composePrefill?.cc).toBe('bob@example.com, carol@example.com, dave@example.com')
  })

  it('无 cc 的邮件:cc 为空 string', async () => {
    await mountLayoutOn()
    setUser('me@example.com')
    setSelectedEmail({
      id: 'e5',
      subject: 'No cc',
      from: [{ email: 'alice@example.com' }],
      to: [{ email: 'me@example.com' }],
      cc: [],
      textBody: '',
    })
    pressA()
    const ui = useUiStore()
    expect(ui.composePrefill?.to).toBe('alice@example.com')
    // 原 to 里只有 me(被排除),cc 空 → 结果 cc 空 string
    expect(ui.composePrefill?.cc).toBe('')
  })

  it('无 selectedEmail 时按 a 不触发 compose', async () => {
    await mountLayoutOn()
    setUser('me@example.com')
    // 不 set selectedEmail
    pressA()
    const ui = useUiStore()
    expect(ui.composeOpen).toBe(false)
  })
})
