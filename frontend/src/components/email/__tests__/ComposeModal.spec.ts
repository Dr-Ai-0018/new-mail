import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'
import { nextTick } from 'vue'
import ComposeModal from '../ComposeModal.vue'
import { useUiStore } from '@/stores/ui'
import { useAuthStore } from '@/stores/auth'

vi.mock('@/api/emails', () => ({
  sendEmail: vi.fn(),
  uploadAttachment: vi.fn(),
  saveDraft: vi.fn(),
}))

vi.mock('@/api/users', () => ({
  getSettings: vi.fn().mockResolvedValue({
    language: 'en',
    timezone: '',
    emailsPerPage: 50,
    textSignature: '',
    htmlSignature: '',
    signatureEnabled: false,
  }),
}))

import * as emailApi from '@/api/emails'

// RichTextEditor 用轻量 stub 替代，避免单元测试依赖 tiptap 真实渲染。
// 暴露 textarea + getText/isEmpty，使既有 `find('textarea').setValue(...)` 仍可用。
const RichTextEditorStub = {
  props: ['modelValue', 'placeholder'],
  emits: ['update:modelValue'],
  template:
    '<textarea :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)"></textarea>',
  methods: {
    getText(): string {
      return String((this as { modelValue?: string }).modelValue ?? '').replace(/<[^>]*>/g, '')
    },
    isEmpty(): boolean {
      return !(this as { modelValue?: string }).modelValue
    },
  },
}

function mountModal() {
  return mount(ComposeModal, {
    global: {
      stubs: {
        Teleport: true,
        Transition: false,
        RichTextEditor: RichTextEditorStub,
      },
    },
  })
}

describe('ComposeModal', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    localStorage.clear()
  })

  describe('rendering', () => {
    it('should not render when composeOpen is false', () => {
      const wrapper = mountModal()
      expect(wrapper.find('.compose-modal').exists()).toBe(false)
    })

    it('should render when composeOpen is true', async () => {
      const ui = useUiStore()
      ui.composeOpen = true
      const wrapper = mountModal()
      await nextTick()
      expect(wrapper.find('.compose-modal').exists()).toBe(true)
    })

    it('should show user email in From field', async () => {
      const ui = useUiStore()
      const auth = useAuthStore()
      ui.composeOpen = true
      auth.user = {
        id: 1, username: 'test', email: 'me@example.com',
        display_name: 'Test', is_active: true, is_admin: false,
      }
      const wrapper = mountModal()
      await nextTick()
      expect(wrapper.find('.compose-from').text()).toBe('me@example.com')
    })
  })

  describe('form validation', () => {
    it('should show error when sending with no recipient', async () => {
      const ui = useUiStore()
      ui.composeOpen = true
      const wrapper = mountModal()
      await nextTick()

      // Set subject but no "to"
      await wrapper.find('.compose-input[placeholder="Subject"]').setValue('Test Subject')

      await wrapper.find('.compose-send').trigger('click')
      await flushPromises()

      expect(wrapper.find('.compose-error').text()).toBe('Please enter at least one recipient')
      expect(emailApi.sendEmail).not.toHaveBeenCalled()
    })

    it('should show error when sending with no subject', async () => {
      const ui = useUiStore()
      ui.composeOpen = true
      const wrapper = mountModal()
      await nextTick()

      // Set "to" but no subject
      const inputs = wrapper.findAll('.compose-input')
      await inputs[0]!.setValue('recipient@example.com')

      await wrapper.find('.compose-send').trigger('click')
      await flushPromises()

      expect(wrapper.find('.compose-error').text()).toBe('Please enter a subject')
    })
  })

  describe('send flow', () => {
    it('should call sendEmail with correct payload', async () => {
      vi.mocked(emailApi.sendEmail).mockResolvedValue({ status: 'sent', email_id: 'e1' })
      const ui = useUiStore()
      ui.composeOpen = true
      const wrapper = mountModal()
      await nextTick()

      const inputs = wrapper.findAll('.compose-input')
      await inputs[0]!.setValue('alice@example.com')
      await inputs[1]!.setValue('Hello Alice')
      await wrapper.find('textarea').setValue('Hi there!')

      await wrapper.find('.compose-send').trigger('click')
      await flushPromises()

      expect(emailApi.sendEmail).toHaveBeenCalledWith(
        expect.objectContaining({
          to: [{ email: 'alice@example.com' }],
          subject: 'Hello Alice',
          text_body: 'Hi there!',
        }),
      )
    })

    it('should close modal after successful send', async () => {
      vi.mocked(emailApi.sendEmail).mockResolvedValue({ status: 'sent', email_id: 'e1' })
      const ui = useUiStore()
      ui.composeOpen = true
      const wrapper = mountModal()
      await nextTick()

      const inputs = wrapper.findAll('.compose-input')
      await inputs[0]!.setValue('alice@example.com')
      await inputs[1]!.setValue('Hello')
      await wrapper.find('textarea').setValue('Body')

      await wrapper.find('.compose-send').trigger('click')
      await flushPromises()

      expect(ui.composeOpen).toBe(false)
    })

    it('should show error on send failure', async () => {
      vi.mocked(emailApi.sendEmail).mockRejectedValue({ message: 'Server error' })
      const ui = useUiStore()
      ui.composeOpen = true
      const wrapper = mountModal()
      await nextTick()

      const inputs = wrapper.findAll('.compose-input')
      await inputs[0]!.setValue('alice@example.com')
      await inputs[1]!.setValue('Hello')
      await wrapper.find('textarea').setValue('Body')

      await wrapper.find('.compose-send').trigger('click')
      await flushPromises()

      expect(wrapper.find('.compose-error').text()).toBe('Server error')
      expect(ui.composeOpen).toBe(true)
    })

    it('should parse multiple recipients', async () => {
      vi.mocked(emailApi.sendEmail).mockResolvedValue({ status: 'sent', email_id: 'e1' })
      const ui = useUiStore()
      ui.composeOpen = true
      const wrapper = mountModal()
      await nextTick()

      const inputs = wrapper.findAll('.compose-input')
      await inputs[0]!.setValue('a@b.c, d@e.f; g@h.i')
      await inputs[1]!.setValue('Multi')
      await wrapper.find('textarea').setValue('Body')

      await wrapper.find('.compose-send').trigger('click')
      await flushPromises()

      expect(emailApi.sendEmail).toHaveBeenCalledWith(
        expect.objectContaining({
          to: [
            { email: 'a@b.c' },
            { email: 'd@e.f' },
            { email: 'g@h.i' },
          ],
        }),
      )
    })
  })

  describe('prefill', () => {
    it('should populate fields from composePrefill (reply)', async () => {
      const ui = useUiStore()
      const wrapper = mountModal()

      // Open AFTER mount so the watch fires
      ui.openComposeWith({
        to: 'sender@example.com',
        subject: 'Re: Original Subject',
        body: '\n\n--- Original Message ---\n> quoted text',
        inReplyToId: 'msg-42',
      })
      await nextTick()
      await nextTick()

      const inputs = wrapper.findAll('.compose-input')
      expect((inputs[0]!.element as HTMLInputElement).value).toBe('sender@example.com')
      expect((inputs[1]!.element as HTMLInputElement).value).toBe('Re: Original Subject')
    })
  })

  describe('draft auto-save', () => {
    it('should show restore banner when draft exists in localStorage', async () => {
      localStorage.setItem('kb-compose-draft', JSON.stringify({
        to: 'draft@example.com',
        subject: 'Draft Subject',
        body: 'Draft body',
        savedAt: Date.now(),
      }))

      const ui = useUiStore()
      const wrapper = mountModal()
      // Open AFTER mount so the watch fires
      ui.composeOpen = true
      await nextTick()
      await nextTick()

      expect(wrapper.find('.draft-banner').exists()).toBe(true)
      expect(wrapper.find('.draft-banner').text()).toContain('unsaved draft')
    })

    it('should restore draft when clicking Restore', async () => {
      localStorage.setItem('kb-compose-draft', JSON.stringify({
        to: 'draft@example.com',
        subject: 'Draft Subject',
        body: 'Draft body',
        savedAt: Date.now(),
      }))

      const ui = useUiStore()
      const wrapper = mountModal()
      ui.composeOpen = true
      await nextTick()
      await nextTick()

      await wrapper.find('.draft-restore-btn').trigger('click')
      await nextTick()

      const inputs = wrapper.findAll('.compose-input')
      expect((inputs[0]!.element as HTMLInputElement).value).toBe('draft@example.com')
      expect((inputs[1]!.element as HTMLInputElement).value).toBe('Draft Subject')
      expect(wrapper.find('.draft-banner').exists()).toBe(false)
    })

    it('should discard draft when clicking Discard', async () => {
      localStorage.setItem('kb-compose-draft', JSON.stringify({
        to: 'draft@example.com',
        subject: 'Draft Subject',
        body: 'Draft body',
        savedAt: Date.now(),
      }))

      const ui = useUiStore()
      const wrapper = mountModal()
      ui.composeOpen = true
      await nextTick()
      await nextTick()

      await wrapper.find('.draft-discard-btn').trigger('click')
      await nextTick()

      expect(wrapper.find('.draft-banner').exists()).toBe(false)
      expect(localStorage.getItem('kb-compose-draft')).toBeNull()
    })

    it('should not show banner for expired drafts (>7 days)', async () => {
      localStorage.setItem('kb-compose-draft', JSON.stringify({
        to: 'old@example.com',
        subject: 'Old',
        body: 'Old body',
        savedAt: Date.now() - 8 * 24 * 60 * 60 * 1000,
      }))

      const ui = useUiStore()
      const wrapper = mountModal()
      ui.composeOpen = true
      await nextTick()
      await nextTick()

      expect(wrapper.find('.draft-banner').exists()).toBe(false)
    })

    it('should not show banner when opening with prefill', async () => {
      localStorage.setItem('kb-compose-draft', JSON.stringify({
        to: 'draft@example.com',
        subject: 'Draft',
        body: 'Body',
        savedAt: Date.now(),
      }))

      const ui = useUiStore()
      const wrapper = mountModal()
      ui.openComposeWith({ to: 'reply@example.com', subject: 'Re: Hi' })
      await nextTick()
      await nextTick()

      expect(wrapper.find('.draft-banner').exists()).toBe(false)
    })

    it('should clear draft from localStorage on successful send', async () => {
      vi.mocked(emailApi.sendEmail).mockResolvedValue({ status: 'sent', email_id: 'e1' })
      localStorage.setItem('kb-compose-draft', JSON.stringify({
        to: 'x@y.z', subject: 'S', body: 'B', savedAt: Date.now(),
      }))

      const ui = useUiStore()
      const wrapper = mountModal()
      ui.composeOpen = true
      await nextTick()
      await nextTick()

      const inputs = wrapper.findAll('.compose-input')
      await inputs[0]!.setValue('alice@example.com')
      await inputs[1]!.setValue('Hello')
      await wrapper.find('textarea').setValue('Body')

      await wrapper.find('.compose-send').trigger('click')
      await flushPromises()

      expect(localStorage.getItem('kb-compose-draft')).toBeNull()
    })
  })

  describe('CC field (CC-only)', () => {
    it('默认折叠:不显示 Cc 输入,只显示 Cc 展开链接', async () => {
      const ui = useUiStore()
      ui.composeOpen = true
      const wrapper = mountModal()
      await nextTick()

      const inputs = wrapper.findAll('.compose-input')
      const placeholders = inputs.map((i) => (i.element as HTMLInputElement).placeholder)
      expect(placeholders).not.toContain('cc@example.com')

      const toggle = wrapper.find('.compose-cc-toggle')
      expect(toggle.exists()).toBe(true)
      expect(toggle.text()).toBe('Cc')
    })

    it('点 Cc 链接展开 Cc 输入行,再点 Hide 收起但 model 保留', async () => {
      const ui = useUiStore()
      ui.composeOpen = true
      const wrapper = mountModal()
      await nextTick()

      // 展开
      await wrapper.find('.compose-cc-toggle').trigger('click')
      await nextTick()
      let ccInput = wrapper
        .findAll('.compose-input')
        .find((i) => (i.element as HTMLInputElement).placeholder === 'cc@example.com')
      expect(ccInput).toBeTruthy()

      // 输入值
      await ccInput!.setValue('cc1@example.com, cc2@example.com')

      // 收起 → cc input 从 DOM 移除,但 model 保留
      const hideBtn = wrapper.findAll('.compose-cc-toggle').find((b) => b.text() === 'Hide')
      expect(hideBtn).toBeTruthy()
      await hideBtn!.trigger('click')
      await nextTick()

      const hiddenCheck = wrapper
        .findAll('.compose-input')
        .find((i) => (i.element as HTMLInputElement).placeholder === 'cc@example.com')
      expect(hiddenCheck).toBeUndefined()

      // 再展开,值仍在(model 未清)
      await wrapper.find('.compose-cc-toggle').trigger('click')
      await nextTick()
      ccInput = wrapper
        .findAll('.compose-input')
        .find((i) => (i.element as HTMLInputElement).placeholder === 'cc@example.com')
      expect((ccInput!.element as HTMLInputElement).value).toBe('cc1@example.com, cc2@example.com')
    })

    it('prefill.cc 非空时打开 Compose 自动展开 Cc 且 input 显示预填值', async () => {
      const ui = useUiStore()
      const wrapper = mountModal()
      // mount 后再 open,watch 才会 fire(与既有 prefill 测试同 pattern)
      ui.openComposeWith({
        to: 'reply@example.com',
        cc: 'cc-guy@example.com',
        subject: 'Re: X',
      })
      await nextTick()
      await nextTick()

      const ccInput = wrapper
        .findAll('.compose-input')
        .find((i) => (i.element as HTMLInputElement).placeholder === 'cc@example.com')
      expect(ccInput).toBeTruthy()
      expect((ccInput!.element as HTMLInputElement).value).toBe('cc-guy@example.com')
    })

    it('send payload 包含 cc(parseRecipients 处理逗号分隔)', async () => {
      vi.mocked(emailApi.sendEmail).mockResolvedValue({ status: 'sent', email_id: 'e1' })
      const ui = useUiStore()
      const wrapper = mountModal()
      ui.openComposeWith({
        to: 'a@b.c',
        cc: 'cc1@x.y, cc2@x.y',
        subject: 'Hi',
      })
      await nextTick()
      await nextTick()

      await wrapper.find('textarea').setValue('Body')
      await wrapper.find('.compose-send').trigger('click')
      await flushPromises()

      expect(emailApi.sendEmail).toHaveBeenCalledWith(
        expect.objectContaining({
          to: [{ email: 'a@b.c' }],
          cc: [{ email: 'cc1@x.y' }, { email: 'cc2@x.y' }],
        }),
      )
    })

    it('隐藏字段含值时 send 依然带 cc(不因 UI 收起而偷偷丢字段)', async () => {
      vi.mocked(emailApi.sendEmail).mockResolvedValue({ status: 'sent', email_id: 'e1' })
      const ui = useUiStore()
      const wrapper = mountModal()
      ui.openComposeWith({
        to: 'a@b.c',
        cc: 'hidden-cc@x.y',
        subject: 'Hi',
      })
      await nextTick()
      await nextTick()

      // 手动 hide(模拟用户收起)
      const hideBtn = wrapper.findAll('.compose-cc-toggle').find((b) => b.text() === 'Hide')
      await hideBtn!.trigger('click')
      await nextTick()
      // CC 已从 DOM 移除
      const ccInputGone = wrapper
        .findAll('.compose-input')
        .find((i) => (i.element as HTMLInputElement).placeholder === 'cc@example.com')
      expect(ccInputGone).toBeUndefined()

      await wrapper.find('textarea').setValue('Body')
      await wrapper.find('.compose-send').trigger('click')
      await flushPromises()

      // send 依然带 cc(model 未随 UI 收起而清)
      expect(emailApi.sendEmail).toHaveBeenCalledWith(
        expect.objectContaining({
          cc: [{ email: 'hidden-cc@x.y' }],
        }),
      )
    })

    it('local draft save + restore 覆盖 cc', async () => {
      const ui = useUiStore()
      ui.composeOpen = true
      const wrapper = mountModal()
      await nextTick()

      // 展开 Cc,填 To/Cc/Subject
      await wrapper.find('.compose-cc-toggle').trigger('click')
      await nextTick()
      const inputs = wrapper.findAll('.compose-input')
      const toIn = inputs.find((i) => (i.element as HTMLInputElement).placeholder === 'recipient@example.com')!
      const ccIn = inputs.find((i) => (i.element as HTMLInputElement).placeholder === 'cc@example.com')!
      const subjIn = inputs.find((i) => (i.element as HTMLInputElement).placeholder === 'Subject')!
      await toIn.setValue('to@x.y')
      await ccIn.setValue('draft-cc@x.y')
      await subjIn.setValue('Draft with cc')

      // 关掉 → close 触发 saveDraftToLocal
      await wrapper.find('.compose-close').trigger('click')
      const raw = localStorage.getItem('kb-compose-draft')
      expect(raw).toBeTruthy()
      const draft = JSON.parse(raw!) as { cc?: string }
      expect(draft.cc).toBe('draft-cc@x.y')

      // 重开 → 展示 restore banner → restore → cc 展开且值完整
      ui.composeOpen = true
      await nextTick()
      await nextTick()
      await wrapper.find('.draft-restore-btn').trigger('click')
      await nextTick()

      const ccInAfter = wrapper
        .findAll('.compose-input')
        .find((i) => (i.element as HTMLInputElement).placeholder === 'cc@example.com')
      expect(ccInAfter).toBeTruthy()
      expect((ccInAfter!.element as HTMLInputElement).value).toBe('draft-cc@x.y')
    })
  })

  describe('close', () => {
    it('should close modal on close button click', async () => {
      const ui = useUiStore()
      ui.composeOpen = true
      const wrapper = mountModal()
      await nextTick()

      await wrapper.find('.compose-close').trigger('click')
      expect(ui.composeOpen).toBe(false)
    })
  })
})
