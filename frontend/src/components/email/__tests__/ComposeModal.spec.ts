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
