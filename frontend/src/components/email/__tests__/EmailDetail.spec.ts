// @vitest-environment jsdom

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'
import EmailDetail from '../EmailDetail.vue'
import { useEmailStore } from '@/stores/email'
import { useUiStore } from '@/stores/ui'
import type { EmailDetail as EmailDetailData } from '@/types'

const { fetchWithAuthMock, toastErrorMock } = vi.hoisted(() => ({
  fetchWithAuthMock: vi.fn(),
  toastErrorMock: vi.fn(),
}))

enableAutoUnmount(afterEach)

vi.mock('@/api/client', () => ({
  api: { fetchWithAuth: fetchWithAuthMock },
}))

vi.mock('@/composables/useToast', () => ({
  useToast: () => ({
    error: toastErrorMock,
    info: vi.fn(),
    success: vi.fn(),
  }),
}))

vi.mock('@/api/emails', () => ({
  getMailboxes: vi.fn(),
  listEmails: vi.fn(),
  getEmail: vi.fn(),
  markRead: vi.fn(),
  markUnread: vi.fn(),
  deleteEmail: vi.fn(),
  starEmail: vi.fn(),
  unstarEmail: vi.fn(),
  archiveEmail: vi.fn(),
  batchEmails: vi.fn(),
  getThread: vi.fn(),
  getAttachmentUrl: vi.fn((eid: string, bid: string) => `/api/v1/emails/${eid}/attachments/${bid}`),
}))

function makeEmail(overrides: Partial<EmailDetailData> = {}): EmailDetailData {
  return {
    id: 'em-1',
    subject: 'Test Subject',
    from: [{ email: 'alice@example.com', name: 'Alice Smith' }],
    to: [{ email: 'me@example.com' }],
    receivedAt: '2026-06-01T10:00:00Z',
    preview: 'Hello there...',
    keywords: { '$seen': true },
    bodyValues: {
      'part1': { value: '<p>Hello World</p>' },
    },
    htmlBody: [{ partId: 'part1', type: 'text/html' }],
    textBody: [{ partId: 'part1', type: 'text/plain' }],
    attachments: [],
    ...overrides,
  }
}

function mountDetail() {
  return mount(EmailDetail)
}

describe('EmailDetail', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    fetchWithAuthMock.mockResolvedValue({
      ok: false,
      status: 500,
    })
  })

  describe('loading state', () => {
    it('should show skeleton when loading', () => {
      const store = useEmailStore()
      store.loadingDetail = true
      const wrapper = mountDetail()
      expect(wrapper.find('.skeleton-title').exists()).toBe(true)
    })
  })

  describe('error state', () => {
    it('should show error message', () => {
      const store = useEmailStore()
      store.detailError = 'Could not load email'
      const wrapper = mountDetail()
      expect(wrapper.find('.rd-error').text()).toBe('Could not load email')
    })
  })

  describe('email rendering', () => {
    it('should show subject', () => {
      const store = useEmailStore()
      store.selectedEmail = makeEmail()
      const wrapper = mountDetail()
      expect(wrapper.find('.rd-subj').text()).toBe('Test Subject')
    })

    it('should show (no subject) when missing', () => {
      const store = useEmailStore()
      store.selectedEmail = makeEmail({ subject: null })
      const wrapper = mountDetail()
      expect(wrapper.find('.rd-subj').text()).toBe('(no subject)')
    })

    it('should show sender name and email', () => {
      const store = useEmailStore()
      store.selectedEmail = makeEmail()
      const wrapper = mountDetail()
      expect(wrapper.find('.rd-sender').text()).toBe('Alice Smith')
      expect(wrapper.find('.rd-email').text()).toContain('alice@example.com')
    })

    it('should show sender initials', () => {
      const store = useEmailStore()
      store.selectedEmail = makeEmail()
      const wrapper = mountDetail()
      expect(wrapper.find('.rd-avatar').text()).toBe('AS')
    })

    it('should show recipients', () => {
      const store = useEmailStore()
      store.selectedEmail = makeEmail()
      const wrapper = mountDetail()
      expect(wrapper.find('.rd-to').text()).toContain('me@example.com')
    })
  })

  describe('action buttons', () => {
    it('should render Reply, Forward, Star, Delete buttons', () => {
      const store = useEmailStore()
      store.selectedEmail = makeEmail()
      const wrapper = mountDetail()
      const buttons = wrapper.findAll('.rd-btn')
      expect(buttons).toHaveLength(4)
      expect(buttons[0]!.text()).toContain('Reply')
      expect(buttons[1]!.text()).toContain('Forward')
      expect(buttons[2]!.text()).toContain('Star')
      expect(buttons[3]!.text()).toContain('Delete')
    })

    it('should show "Starred" when email is flagged', () => {
      const store = useEmailStore()
      store.selectedEmail = makeEmail({ keywords: { '$flagged': true } })
      const wrapper = mountDetail()
      const starBtn = wrapper.findAll('.rd-btn')[2]!
      expect(starBtn.text()).toContain('Starred')
      expect(starBtn.classes()).toContain('rd-btn-starred')
    })

    it('should open compose with reply prefill', async () => {
      const store = useEmailStore()
      const ui = useUiStore()
      store.selectedEmail = makeEmail({
        bodyValues: { 'part1': { value: 'Original text' } },
        textBody: [{ partId: 'part1', type: 'text/plain' }],
      })

      const wrapper = mountDetail()
      await wrapper.findAll('.rd-btn')[0]!.trigger('click')

      expect(ui.composeOpen).toBe(true)
      expect(ui.composePrefill?.to).toBe('alice@example.com')
      expect(ui.composePrefill?.subject).toBe('Re: Test Subject')
      expect(ui.composePrefill?.inReplyToId).toBe('em-1')
    })

    it('should open compose with forward prefill', async () => {
      const store = useEmailStore()
      const ui = useUiStore()
      store.selectedEmail = makeEmail()

      const wrapper = mountDetail()
      await wrapper.findAll('.rd-btn')[1]!.trigger('click')

      expect(ui.composeOpen).toBe(true)
      expect(ui.composePrefill?.to).toBe('')
      expect(ui.composePrefill?.subject).toBe('Fwd: Test Subject')
    })
  })

  describe('HTML security rendering (DOMPurify)', () => {
    it('should render safe HTML from bodyValues', () => {
      const store = useEmailStore()
      store.selectedEmail = makeEmail({
        bodyValues: { 'part1': { value: '<p>Safe content</p>' } },
        htmlBody: [{ partId: 'part1', type: 'text/html' }],
      })
      const wrapper = mountDetail()
      expect(wrapper.find('.rd-body').html()).toContain('Safe content')
    })

    it('should strip script tags', () => {
      const store = useEmailStore()
      store.selectedEmail = makeEmail({
        bodyValues: {
          'part1': { value: '<p>Hello</p><script>alert("xss")</script>' },
        },
        htmlBody: [{ partId: 'part1', type: 'text/html' }],
      })
      const wrapper = mountDetail()
      const html = wrapper.find('.rd-body').html()
      expect(html).not.toContain('<script')
      expect(html).not.toContain('alert')
      expect(html).toContain('Hello')
    })

    it('should strip iframe tags', () => {
      const store = useEmailStore()
      store.selectedEmail = makeEmail({
        bodyValues: {
          // about:blank 仍覆盖危险 iframe 标签清洗，同时避免 happy-dom 在销毁后继续外网导航。
          'part1': { value: '<p>Text</p><iframe src="about:blank"></iframe>' },
        },
        htmlBody: [{ partId: 'part1', type: 'text/html' }],
      })
      const wrapper = mountDetail()
      expect(wrapper.find('.rd-body').html()).not.toContain('<iframe')
    })

    it('should strip form tags', () => {
      const store = useEmailStore()
      store.selectedEmail = makeEmail({
        bodyValues: {
          'part1': { value: '<form action="https://evil.com"><p>Phishing</p></form>' },
        },
        htmlBody: [{ partId: 'part1', type: 'text/html' }],
      })
      const wrapper = mountDetail()
      const html = wrapper.find('.rd-body').html()
      expect(html).not.toContain('<form')
      expect(html).not.toContain('action=')
    })

    it('should strip style tags (CSS exfiltration)', () => {
      const store = useEmailStore()
      store.selectedEmail = makeEmail({
        bodyValues: {
          'part1': { value: '<style>body{background:url("https://evil.com/track")}</style><p>Text</p>' },
        },
        htmlBody: [{ partId: 'part1', type: 'text/html' }],
      })
      const wrapper = mountDetail()
      expect(wrapper.find('.rd-body').html()).not.toContain('<style')
    })

    it('should strip style attributes (inline CSS)', () => {
      const store = useEmailStore()
      store.selectedEmail = makeEmail({
        bodyValues: {
          'part1': { value: '<p style="background:url(https://evil.com/track)">Text</p>' },
        },
        htmlBody: [{ partId: 'part1', type: 'text/html' }],
      })
      const wrapper = mountDetail()
      expect(wrapper.find('.rd-body').html()).not.toContain('style=')
    })

    it('should strip object tags', () => {
      const store = useEmailStore()
      store.selectedEmail = makeEmail({
        bodyValues: {
          'part1': { value: '<object data="flash.swf" type="application/x-shockwave-flash"></object><p>Text</p>' },
        },
        htmlBody: [{ partId: 'part1', type: 'text/html' }],
      })
      const wrapper = mountDetail()
      const html = wrapper.find('.rd-body').html()
      expect(html).not.toContain('<object')
      expect(html).toContain('Text')
    })

    it('should strip SVG tags (SVG XSS)', () => {
      const store = useEmailStore()
      store.selectedEmail = makeEmail({
        bodyValues: {
          'part1': { value: '<svg onload="alert(1)"><circle r="40"></circle></svg><p>Text</p>' },
        },
        htmlBody: [{ partId: 'part1', type: 'text/html' }],
      })
      const wrapper = mountDetail()
      expect(wrapper.find('.rd-body').html()).not.toContain('<svg')
    })

    it('should block external images (tracking pixels)', () => {
      const store = useEmailStore()
      store.selectedEmail = makeEmail({
        bodyValues: {
          'part1': { value: '<img src="https://tracker.evil.com/pixel.gif" alt="logo"><p>Text</p>' },
        },
        htmlBody: [{ partId: 'part1', type: 'text/html' }],
      })
      const wrapper = mountDetail()
      const html = wrapper.find('.rd-body').html()
      // afterSanitizeAttributes hook moves src to data-blocked-src
      // The original src= attribute should be removed
      expect(html).toContain('data-blocked-src')
      expect(html).toContain('External image')
      // img should NOT have a working src pointing to the tracker
      const imgEl = wrapper.find('.rd-body img')
      expect(imgEl.exists()).toBe(true)
      expect(imgEl.attributes('src')).toBeUndefined()
    })

    it('should allow data: URI images', () => {
      const store = useEmailStore()
      const dataUri = 'data:image/png;base64,iVBORw0KGgo='
      store.selectedEmail = makeEmail({
        bodyValues: {
          'part1': { value: `<img src="${dataUri}" alt="inline">` },
        },
        htmlBody: [{ partId: 'part1', type: 'text/html' }],
      })
      const wrapper = mountDetail()
      expect(wrapper.find('.rd-body').html()).toContain(dataUri)
    })

    it('should strip javascript: links', () => {
      const store = useEmailStore()
      store.selectedEmail = makeEmail({
        bodyValues: {
          'part1': { value: '<a href="javascript:alert(1)">click me</a>' },
        },
        htmlBody: [{ partId: 'part1', type: 'text/html' }],
      })
      const wrapper = mountDetail()
      expect(wrapper.find('.rd-body').html()).not.toContain('javascript:')
    })

    it('should strip id and name attributes (DOM Clobbering)', () => {
      const store = useEmailStore()
      store.selectedEmail = makeEmail({
        bodyValues: {
          'part1': { value: '<div id="__proto__"><a name="constructor">link</a></div>' },
        },
        htmlBody: [{ partId: 'part1', type: 'text/html' }],
      })
      const wrapper = mountDetail()
      const html = wrapper.find('.rd-body').html()
      expect(html).not.toContain('id=')
      expect(html).not.toContain('name=')
    })
  })

  describe('plain text fallback', () => {
    it('should render plain text when no HTML body', () => {
      const store = useEmailStore()
      store.selectedEmail = makeEmail({
        bodyValues: { 'part1': { value: 'Line 1\nLine 2\nLine 3' } },
        htmlBody: [],
        textBody: [{ partId: 'part1', type: 'text/plain' }],
      })
      const wrapper = mountDetail()
      const html = wrapper.find('.rd-body').html()
      expect(html).toContain('Line 1')
      expect(html).toContain('Line 2')
    })
  })

  describe('attachments', () => {
    it('should render attachment list', () => {
      const store = useEmailStore()
      store.selectedEmail = makeEmail({
        attachments: [
          { blobId: 'b1', name: 'document.pdf', type: 'application/pdf', size: 1024 },
          { blobId: 'b2', name: 'photo.jpg', type: 'image/jpeg', size: 2048576 },
        ],
      })
      const wrapper = mountDetail()
      expect(wrapper.find('.rd-attachments').exists()).toBe(true)
      expect(wrapper.find('.rd-att-header').text()).toContain('2 attachments')
      expect(wrapper.findAll('.rd-att-item')).toHaveLength(2)
    })

    it('should not show attachments section when empty', () => {
      const store = useEmailStore()
      store.selectedEmail = makeEmail({ attachments: [] })
      const wrapper = mountDetail()
      expect(wrapper.find('.rd-attachments').exists()).toBe(false)
    })

    it.each([401, 403])('should explain attachment authorization failure for %s', async (status) => {
      fetchWithAuthMock.mockResolvedValue({ ok: false, status })
      const store = useEmailStore()
      store.selectedEmail = makeEmail({
        attachments: [
          { blobId: 'protected-blob', name: 'private.txt', type: 'text/plain', size: 12 },
        ],
      })
      const wrapper = mountDetail()

      await wrapper.find('.rd-att-item').trigger('click')
      await flushPromises()

      expect(fetchWithAuthMock).toHaveBeenCalledWith(
        '/emails/em-1/attachments/protected-blob',
        { method: 'GET' },
      )
      expect(toastErrorMock).toHaveBeenCalledWith('无权下载该附件')
    })

    it.each([404, 410])('should explain expired or missing attachment for %s', async (status) => {
      fetchWithAuthMock.mockResolvedValue({ ok: false, status })
      const store = useEmailStore()
      store.selectedEmail = makeEmail({
        attachments: [
          { blobId: 'expired-blob', name: 'expired.txt', type: 'text/plain', size: 12 },
        ],
      })
      const wrapper = mountDetail()

      await wrapper.find('.rd-att-item').trigger('click')
      await flushPromises()

      expect(toastErrorMock).toHaveBeenCalledWith('附件已失效或不存在')
    })

    it('should keep a generic error for other attachment failures', async () => {
      fetchWithAuthMock.mockResolvedValue({ ok: false, status: 500 })
      const store = useEmailStore()
      store.selectedEmail = makeEmail({
        attachments: [
          { blobId: 'failed-blob', name: 'failed.txt', type: 'text/plain', size: 12 },
        ],
      })
      const wrapper = mountDetail()

      await wrapper.find('.rd-att-item').trigger('click')
      await flushPromises()

      expect(toastErrorMock).toHaveBeenCalledWith('附件下载失败')
    })
  })

  describe('thread view', () => {
    it('should show thread when more than 1 message', () => {
      const store = useEmailStore()
      store.selectedEmail = makeEmail()
      store.threadEmails = [
        makeEmail({ id: 'em-1' }),
        makeEmail({ id: 'em-2', subject: 'Re: Test Subject', from: [{ email: 'bob@example.com', name: 'Bob' }] }),
      ]
      const wrapper = mountDetail()
      expect(wrapper.find('.rd-thread').exists()).toBe(true)
      expect(wrapper.find('.rd-thread-header').text()).toContain('2 messages')
      expect(wrapper.findAll('.rd-thread-item')).toHaveLength(2)
    })

    it('should not show thread for single message', () => {
      const store = useEmailStore()
      store.selectedEmail = makeEmail()
      store.threadEmails = [makeEmail()]
      const wrapper = mountDetail()
      expect(wrapper.find('.rd-thread').exists()).toBe(false)
    })

    it('should mark current email in thread', () => {
      const store = useEmailStore()
      store.selectedEmail = makeEmail({ id: 'em-1' })
      store.threadEmails = [
        makeEmail({ id: 'em-1' }),
        makeEmail({ id: 'em-2' }),
      ]
      const wrapper = mountDetail()
      const items = wrapper.findAll('.rd-thread-item')
      expect(items[0]!.classes()).toContain('current')
      expect(items[1]!.classes()).not.toContain('current')
    })
  })
})
