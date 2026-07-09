import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'
import { nextTick } from 'vue'
import EmailList from '../EmailList.vue'
import { useEmailStore } from '@/stores/email'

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
}))

const mockEmails = [
  {
    id: 'em-1',
    subject: 'First Email',
    from: [{ email: 'alice@example.com', name: 'Alice Smith' }],
    receivedAt: new Date().toISOString(),
    preview: 'Hello from Alice...',
    keywords: { '$seen': true },
  },
  {
    id: 'em-2',
    subject: 'Unread Message',
    from: [{ email: 'bob@example.com', name: 'Bob' }],
    receivedAt: new Date(Date.now() - 86400000).toISOString(),
    preview: 'Meeting tomorrow',
    keywords: {},
  },
  {
    id: 'em-3',
    subject: 'Starred Item',
    from: [{ email: 'carol@example.com' }],
    receivedAt: new Date(Date.now() - 172800000).toISOString(),
    preview: 'Important stuff',
    keywords: { '$flagged': true, '$seen': true },
  },
]

function mountList() {
  return mount(EmailList)
}

describe('EmailList', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  describe('loading state', () => {
    it('should show loading overlay when loading', () => {
      const store = useEmailStore()
      store.loadingEmails = true
      const wrapper = mountList()
      expect(wrapper.find('.list-loading-overlay').exists()).toBe(true)
      expect(wrapper.find('.list-spinner').exists()).toBe(true)
      expect(wrapper.find('.list-empty').exists()).toBe(false)
    })
  })

  describe('error state', () => {
    it('should show error message', () => {
      const store = useEmailStore()
      store.emailError = 'Failed to load'
      const wrapper = mountList()
      expect(wrapper.find('.list-error').text()).toBe('Failed to load')
    })
  })

  describe('empty state', () => {
    it('should show "No emails here" for empty list', () => {
      const store = useEmailStore()
      store.emails = []
      store.currentFilter = 'all'
      const wrapper = mountList()
      expect(wrapper.find('.list-empty').text()).toBe('No emails here')
    })

    it('should show "No matching emails" when filter is active', () => {
      const store = useEmailStore()
      store.emails = []
      store.currentFilter = 'unread'
      const wrapper = mountList()
      expect(wrapper.find('.list-empty').text()).toBe('No matching emails')
    })
  })

  describe('email rendering', () => {
    it('should render all emails', () => {
      const store = useEmailStore()
      store.emails = mockEmails
      const wrapper = mountList()
      expect(wrapper.findAll('.em')).toHaveLength(3)
    })

    it('should show sender name', () => {
      const store = useEmailStore()
      store.emails = [mockEmails[0]!]
      const wrapper = mountList()
      expect(wrapper.find('.em-from').text()).toBe('Alice Smith')
    })

    it('should fallback to email when no name', () => {
      const store = useEmailStore()
      store.emails = [mockEmails[2]!]
      const wrapper = mountList()
      expect(wrapper.find('.em-from').text()).toBe('carol@example.com')
    })

    it('should show subject', () => {
      const store = useEmailStore()
      store.emails = [mockEmails[0]!]
      const wrapper = mountList()
      expect(wrapper.find('.em-subj').text()).toBe('First Email')
    })

    it('should show "(no subject)" for missing subject', () => {
      const store = useEmailStore()
      store.emails = [{ ...mockEmails[0]!, subject: null }]
      const wrapper = mountList()
      expect(wrapper.find('.em-subj').text()).toBe('(no subject)')
    })

    it('should show preview text', () => {
      const store = useEmailStore()
      store.emails = [mockEmails[0]!]
      const wrapper = mountList()
      expect(wrapper.find('.em-preview').text()).toBe('Hello from Alice...')
    })
  })

  describe('email states', () => {
    it('should mark unread emails with .unread class', () => {
      const store = useEmailStore()
      store.emails = [mockEmails[1]!] // no $seen
      const wrapper = mountList()
      expect(wrapper.find('.em').classes()).toContain('unread')
    })

    it('should not mark read emails with .unread', () => {
      const store = useEmailStore()
      store.emails = [mockEmails[0]!] // has $seen
      const wrapper = mountList()
      expect(wrapper.find('.em').classes()).not.toContain('unread')
    })

    it('should mark selected email with .active class', () => {
      const store = useEmailStore()
      store.emails = [mockEmails[0]!]
      store.selectedEmail = { id: 'em-1' } as any
      const wrapper = mountList()
      expect(wrapper.find('.em').classes()).toContain('active')
    })

    it('should mark focused email with .focused class', () => {
      const store = useEmailStore()
      store.emails = mockEmails
      store.focusedIndex = 1
      const wrapper = mountList()
      const items = wrapper.findAll('.em')
      expect(items[1]!.classes()).toContain('focused')
      expect(items[0]!.classes()).not.toContain('focused')
    })
  })

  describe('hover actions', () => {
    it('should render action buttons for each email', () => {
      const store = useEmailStore()
      store.emails = [mockEmails[0]!]
      const wrapper = mountList()
      const actions = wrapper.find('.em-act')
      expect(actions.exists()).toBe(true)
      expect(actions.findAll('button')).toHaveLength(3) // delete, star, archive
    })
  })

  describe('selection / click', () => {
    it('should set focusedIndex on click', async () => {
      const store = useEmailStore()
      store.emails = mockEmails
      const wrapper = mountList()

      await wrapper.findAll('.em')[1]!.trigger('click')
      expect(store.focusedIndex).toBe(1)
    })
  })

  describe('batch mode', () => {
    it('should show batch toolbar when batchMode is true', () => {
      const store = useEmailStore()
      store.emails = mockEmails
      store.batchMode = true
      const wrapper = mountList()
      expect(wrapper.find('.batch-bar').exists()).toBe(true)
    })

    it('should not show batch toolbar when batchMode is false', () => {
      const store = useEmailStore()
      store.emails = mockEmails
      store.batchMode = false
      const wrapper = mountList()
      expect(wrapper.find('.batch-bar').exists()).toBe(false)
    })

    it('should show checkboxes in batch mode', () => {
      const store = useEmailStore()
      store.emails = mockEmails
      store.batchMode = true
      const wrapper = mountList()
      expect(wrapper.findAll('.em-checkbox')).toHaveLength(3)
    })

    it('should not show checkboxes outside batch mode', () => {
      const store = useEmailStore()
      store.emails = mockEmails
      store.batchMode = false
      const wrapper = mountList()
      expect(wrapper.findAll('.em-checkbox')).toHaveLength(0)
    })

    it('should show selected count in batch toolbar', async () => {
      const store = useEmailStore()
      store.emails = mockEmails
      store.batchMode = true
      store.selectedIds = new Set(['em-1', 'em-2'])
      const wrapper = mountList()
      await nextTick()
      expect(wrapper.find('.batch-selectall').text()).toContain('2 selected')
    })

    it('should show batch action buttons when items are selected', () => {
      const store = useEmailStore()
      store.emails = mockEmails
      store.batchMode = true
      store.selectedIds = new Set(['em-1'])
      const wrapper = mountList()
      expect(wrapper.find('.batch-actions').exists()).toBe(true)
      expect(wrapper.findAll('.batch-actions button')).toHaveLength(5)
    })
  })

  describe('load more', () => {
    it('should show load more button when hasMore', () => {
      const store = useEmailStore()
      store.emails = mockEmails
      store.totalEmails = 10 // more than 3
      const wrapper = mountList()
      expect(wrapper.find('.load-more-btn').exists()).toBe(true)
      expect(wrapper.find('.load-more-btn').text()).toBe('Load more')
    })

    it('should not show load more when all loaded', () => {
      const store = useEmailStore()
      store.emails = mockEmails
      store.totalEmails = 3
      const wrapper = mountList()
      expect(wrapper.find('.load-more-btn').exists()).toBe(false)
    })
  })
})
