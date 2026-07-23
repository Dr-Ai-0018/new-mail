import { describe, it, expect, vi, beforeEach } from 'vitest'
import { setActivePinia, createPinia } from 'pinia'
import { useEmailStore } from '../email'
import type { EmailDetail } from '@/types'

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

import * as emailApi from '@/api/emails'

const mockMailboxes = [
  { id: 'mb-1', name: 'Inbox', role: 'inbox', totalEmails: 10, unreadEmails: 3 },
  { id: 'mb-2', name: 'Sent', role: 'sent', totalEmails: 5, unreadEmails: 0 },
  { id: 'mb-3', name: 'Trash', role: 'trash', totalEmails: 2, unreadEmails: 0 },
  { id: 'mb-4', name: 'Archive', role: 'archive', totalEmails: 0, unreadEmails: 0 },
]

const mockEmails = [
  {
    id: 'em-1',
    subject: 'Hello',
    from: [{ email: 'alice@example.com', name: 'Alice' }],
    receivedAt: '2026-06-01T10:00:00Z',
    preview: 'Hello there...',
    keywords: { '$seen': true },
  },
  {
    id: 'em-2',
    subject: 'Meeting',
    from: [{ email: 'bob@example.com', name: 'Bob' }],
    receivedAt: '2026-06-01T09:00:00Z',
    preview: 'Meeting at 3pm',
    keywords: {},
  },
  {
    id: 'em-3',
    subject: 'Flagged',
    from: [{ email: 'carol@example.com' }],
    receivedAt: '2026-06-01T08:00:00Z',
    preview: 'Important',
    keywords: { '$flagged': true },
  },
]

describe('email store', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  describe('initial state', () => {
    it('should have empty state', () => {
      const store = useEmailStore()
      expect(store.mailboxes).toEqual([])
      expect(store.emails).toEqual([])
      expect(store.selectedEmail).toBeNull()
      expect(store.currentMailboxId).toBeNull()
      expect(store.isStarredView).toBe(false)
      expect(store.currentFilter).toBe('all')
      expect(store.focusedIndex).toBe(-1)
      expect(store.batchMode).toBe(false)
    })
  })

  describe('fetchMailboxes', () => {
    it('should fetch and store mailboxes', async () => {
      vi.mocked(emailApi.getMailboxes).mockResolvedValue(mockMailboxes)

      const store = useEmailStore()
      await store.fetchMailboxes()

      expect(store.mailboxes).toEqual(mockMailboxes)
      expect(store.loadingMailboxes).toBe(false)
    })

    it('should set error on failure', async () => {
      vi.mocked(emailApi.getMailboxes).mockRejectedValue(new Error('Network error'))

      const store = useEmailStore()
      await expect(store.fetchMailboxes()).rejects.toThrow()
      expect(store.mailboxError).toBe('Network error')
      expect(store.mailboxes).toEqual([])
    })
  })

  describe('selectMailbox', () => {
    it('should select mailbox and fetch emails', async () => {
      vi.mocked(emailApi.listEmails).mockResolvedValue({ emails: mockEmails, total: 3 })

      const store = useEmailStore()
      store.mailboxes = mockMailboxes
      await store.selectMailbox('mb-1')

      expect(store.currentMailboxId).toBe('mb-1')
      expect(store.isStarredView).toBe(false)
      expect(store.emails).toEqual(mockEmails)
    })

    it('should reset filter and selection', async () => {
      vi.mocked(emailApi.listEmails).mockResolvedValue({ emails: [], total: 0 })

      const store = useEmailStore()
      store.currentFilter = 'unread'
      store.selectedEmail = { id: 'old' } as EmailDetail
      await store.selectMailbox('mb-1')

      expect(store.currentFilter).toBe('all')
      expect(store.selectedEmail).toBeNull()
    })
  })

  describe('selectStarred', () => {
    it('should enter starred view', async () => {
      vi.mocked(emailApi.listEmails).mockResolvedValue({ emails: [mockEmails[2]!], total: 1 })

      const store = useEmailStore()
      await store.selectStarred()

      expect(store.isStarredView).toBe(true)
      expect(store.currentMailboxId).toBeNull()
      expect(emailApi.listEmails).toHaveBeenCalledWith(
        expect.objectContaining({ flagged: true }),
      )
    })
  })

  describe('setFilter', () => {
    it('should set filter and refetch', async () => {
      vi.mocked(emailApi.listEmails).mockResolvedValue({ emails: [], total: 0 })

      const store = useEmailStore()
      store.currentMailboxId = 'mb-1'
      await store.setFilter('unread')

      expect(store.currentFilter).toBe('unread')
      expect(emailApi.listEmails).toHaveBeenCalledWith(
        expect.objectContaining({ mailboxId: 'mb-1', unread: true }),
      )
    })
  })

  describe('mailboxByRole', () => {
    it('should find mailbox by role', () => {
      const store = useEmailStore()
      store.mailboxes = mockMailboxes
      expect(store.mailboxByRole('inbox')?.id).toBe('mb-1')
      expect(store.mailboxByRole('sent')?.id).toBe('mb-2')
      expect(store.mailboxByRole('nonexistent')).toBeUndefined()
    })
  })

  describe('inboxUnread', () => {
    it('should return inbox unread count', () => {
      const store = useEmailStore()
      store.mailboxes = mockMailboxes
      expect(store.inboxUnread).toBe(3)
    })

    it('should return 0 when no inbox', () => {
      const store = useEmailStore()
      store.mailboxes = []
      expect(store.inboxUnread).toBe(0)
    })
  })

  describe('markEmailRead', () => {
    it('should mark email as read and update unread count', async () => {
      vi.mocked(emailApi.markRead).mockResolvedValue(undefined)

      const store = useEmailStore()
      store.mailboxes = mockMailboxes.map((m) => ({ ...m }))
      store.currentMailboxId = 'mb-1'
      store.emails = [{ ...mockEmails[1]! }] // unread email (no $seen)

      await store.markEmailRead('em-2')

      expect(emailApi.markRead).toHaveBeenCalledWith('em-2')
      expect(store.emails[0]!.keywords?.['$seen']).toBe(true)
      expect(store.mailboxes[0]!.unreadEmails).toBe(2) // was 3
    })
  })

  describe('toggleStar', () => {
    it('should star an unstarred email', async () => {
      vi.mocked(emailApi.starEmail).mockResolvedValue(undefined)

      const store = useEmailStore()
      store.emails = [{ ...mockEmails[0]!, keywords: { '$seen': true } }]

      await store.toggleStar('em-1')

      expect(emailApi.starEmail).toHaveBeenCalledWith('em-1')
      expect(store.emails[0]!.keywords?.['$flagged']).toBe(true)
    })

    it('should unstar a starred email', async () => {
      vi.mocked(emailApi.unstarEmail).mockResolvedValue(undefined)

      const store = useEmailStore()
      store.emails = [{ ...mockEmails[2]!, keywords: { '$flagged': true } }]

      await store.toggleStar('em-3')

      expect(emailApi.unstarEmail).toHaveBeenCalledWith('em-3')
      expect(store.emails[0]!.keywords?.['$flagged']).toBeUndefined()
    })
  })

  describe('deleteEmailById', () => {
    it('should delete and remove from list', async () => {
      vi.mocked(emailApi.deleteEmail).mockResolvedValue(undefined)

      const store = useEmailStore()
      store.emails = [...mockEmails]

      await store.deleteEmailById('em-2')

      expect(store.emails).toHaveLength(2)
      expect(store.emails.find((e) => e.id === 'em-2')).toBeUndefined()
    })

    it('should clear selectedEmail if deleted', async () => {
      vi.mocked(emailApi.deleteEmail).mockResolvedValue(undefined)

      const store = useEmailStore()
      store.emails = [...mockEmails]
      store.selectedEmail = { id: 'em-2' } as EmailDetail

      await store.deleteEmailById('em-2')
      expect(store.selectedEmail).toBeNull()
    })
  })

  describe('archiveEmail', () => {
    it('should archive and remove from list', async () => {
      vi.mocked(emailApi.archiveEmail).mockResolvedValue(undefined)

      const store = useEmailStore()
      store.mailboxes = mockMailboxes
      store.emails = [...mockEmails]

      await store.archiveEmail('em-1')

      expect(emailApi.archiveEmail).toHaveBeenCalledWith('em-1')
      expect(store.emails).toHaveLength(2)
    })

    it('should refresh mailboxes when the archive role is created on demand', async () => {
      vi.mocked(emailApi.archiveEmail).mockResolvedValue(undefined)
      vi.mocked(emailApi.getMailboxes).mockResolvedValue(mockMailboxes)

      const store = useEmailStore()
      store.mailboxes = mockMailboxes.filter((mailbox) => mailbox.role !== 'archive')
      store.emails = [...mockEmails]

      await store.archiveEmail('em-1')

      expect(emailApi.getMailboxes).toHaveBeenCalledOnce()
      expect(store.mailboxByRole('archive')?.id).toBe('mb-4')
    })

    it('should keep the successful archive when the mailbox refresh fails', async () => {
      vi.mocked(emailApi.archiveEmail).mockResolvedValue(undefined)
      vi.mocked(emailApi.getMailboxes).mockRejectedValue(new Error('refresh failed'))

      const store = useEmailStore()
      store.mailboxes = mockMailboxes.filter((mailbox) => mailbox.role !== 'archive')
      store.emails = [...mockEmails]
      store.selectedEmail = { id: 'em-1' } as EmailDetail

      await expect(store.archiveEmail('em-1')).resolves.toBeUndefined()

      expect(store.emails.find((email) => email.id === 'em-1')).toBeUndefined()
      expect(store.selectedEmail).toBeNull()
      expect(store.mailboxError).toBe('refresh failed')
    })
  })

  describe('keyboard navigation', () => {
    it('focusNext should increment index', () => {
      const store = useEmailStore()
      store.emails = mockEmails
      store.focusedIndex = -1

      store.focusNext()
      expect(store.focusedIndex).toBe(0)
      store.focusNext()
      expect(store.focusedIndex).toBe(1)
    })

    it('focusNext should not exceed list length', () => {
      const store = useEmailStore()
      store.emails = mockEmails
      store.focusedIndex = 2

      store.focusNext()
      expect(store.focusedIndex).toBe(2)
    })

    it('focusPrev should decrement index', () => {
      const store = useEmailStore()
      store.emails = mockEmails
      store.focusedIndex = 2

      store.focusPrev()
      expect(store.focusedIndex).toBe(1)
      store.focusPrev()
      expect(store.focusedIndex).toBe(0)
    })

    it('focusPrev should not go below 0', () => {
      const store = useEmailStore()
      store.emails = mockEmails
      store.focusedIndex = 0

      store.focusPrev()
      expect(store.focusedIndex).toBe(0)
    })

    it('openFocused should fetch email detail', async () => {
      vi.mocked(emailApi.getEmail).mockResolvedValue({
        id: 'em-1',
        subject: 'Hello',
      } as EmailDetail)
      vi.mocked(emailApi.getThread).mockResolvedValue({
        threadId: 't1',
        emails: [],
      })

      const store = useEmailStore()
      store.emails = mockEmails
      store.focusedIndex = 0

      await store.openFocused()

      expect(emailApi.getEmail).toHaveBeenCalledWith('em-1')
    })

    it('openFocused should default to the first email when nothing is focused yet', async () => {
      vi.mocked(emailApi.getEmail).mockResolvedValue({
        id: 'em-1',
        subject: 'Hello',
      } as EmailDetail)
      vi.mocked(emailApi.getThread).mockResolvedValue({
        threadId: 't1',
        emails: [],
      })

      const store = useEmailStore()
      store.emails = mockEmails
      expect(store.focusedIndex).toBe(-1)

      await store.openFocused()

      expect(store.focusedIndex).toBe(0)
      expect(emailApi.getEmail).toHaveBeenCalledWith('em-1')
    })
  })

  describe('toggleUnread', () => {
    it('should mark read email as unread', async () => {
      vi.mocked(emailApi.markUnread).mockResolvedValue(undefined)

      const store = useEmailStore()
      // Use fresh copies to avoid shared mutation
      store.mailboxes = mockMailboxes.map((m) => ({ ...m }))
      store.currentMailboxId = 'mb-1'
      store.emails = [{ ...mockEmails[0]!, keywords: { '$seen': true } }]
      store.selectedEmail = { id: 'em-1', keywords: { '$seen': true } } as EmailDetail

      await store.toggleUnread()

      expect(emailApi.markUnread).toHaveBeenCalledWith('em-1')
      expect(store.emails[0]!.keywords?.['$seen']).toBeUndefined()
      expect(store.mailboxes[0]!.unreadEmails).toBe(4) // was 3
    })
  })

  describe('batch operations', () => {
    it('toggleBatchMode should toggle and clear selection', () => {
      const store = useEmailStore()
      store.toggleBatchMode()
      expect(store.batchMode).toBe(true)

      store.selectedIds = new Set(['em-1', 'em-2'])
      store.toggleBatchMode()
      expect(store.batchMode).toBe(false)
      expect(store.selectedIds.size).toBe(0)
    })

    it('toggleSelect should add and remove ids', () => {
      const store = useEmailStore()
      store.toggleSelect('em-1')
      expect(store.selectedIds.has('em-1')).toBe(true)
      store.toggleSelect('em-1')
      expect(store.selectedIds.has('em-1')).toBe(false)
    })

    it('selectAll should select all or deselect all', () => {
      const store = useEmailStore()
      store.emails = mockEmails

      store.selectAll()
      expect(store.selectedIds.size).toBe(3)

      store.selectAll()
      expect(store.selectedIds.size).toBe(0)
    })

    it('batchDelete should call API and remove emails', async () => {
      vi.mocked(emailApi.batchEmails).mockResolvedValue({ success: 2, failed: 0 })

      const store = useEmailStore()
      store.mailboxes = mockMailboxes.map((m) => ({ ...m }))
      store.currentMailboxId = 'mb-1'
      store.totalEmails = 3
      store.emails = [...mockEmails]
      store.selectedIds = new Set(['em-1', 'em-2'])

      await store.batchDelete()

      expect(emailApi.batchEmails).toHaveBeenCalledWith({
        ids: ['em-1', 'em-2'],
        action: 'delete',
      })
      expect(store.emails).toHaveLength(1)
      expect(store.emails[0]!.id).toBe('em-3')
      expect(store.totalEmails).toBe(1)
      expect(store.mailboxes[0]!.unreadEmails).toBe(3)
      expect(store.selectedIds.size).toBe(0)
    })

    it('batchStar should call API and update keywords', async () => {
      vi.mocked(emailApi.batchEmails).mockResolvedValue({ success: 1, failed: 0 })

      const store = useEmailStore()
      store.emails = [{ ...mockEmails[0]!, keywords: {} }]
      store.selectedIds = new Set(['em-1'])

      await store.batchStar()

      expect(emailApi.batchEmails).toHaveBeenCalledWith({
        ids: ['em-1'],
        action: 'star',
      })
      expect(store.emails[0]!.keywords?.['$flagged']).toBe(true)
    })

    it('batchMarkRead should call API and update keywords', async () => {
      vi.mocked(emailApi.batchEmails).mockResolvedValue({ success: 1, failed: 0 })

      const store = useEmailStore()
      store.mailboxes = mockMailboxes.map((m) => ({ ...m }))
      store.currentMailboxId = 'mb-1'
      store.emails = [{ ...mockEmails[1]!, keywords: {} }]
      store.selectedIds = new Set(['em-2'])

      await store.batchMarkRead()

      expect(store.emails[0]!.keywords?.['$seen']).toBe(true)
      expect(store.mailboxes[0]!.unreadEmails).toBe(2)
    })

    it('batchMarkUnread should restore unread count for read emails', async () => {
      vi.mocked(emailApi.batchEmails).mockResolvedValue({ success: 1, failed: 0 })

      const store = useEmailStore()
      store.mailboxes = mockMailboxes.map((m) => ({ ...m }))
      store.currentMailboxId = 'mb-1'
      store.emails = [{ ...mockEmails[0]!, keywords: { '$seen': true } }]
      store.selectedIds = new Set(['em-1'])

      await store.batchMarkUnread()

      expect(store.emails[0]!.keywords?.['$seen']).toBeUndefined()
      expect(store.mailboxes[0]!.unreadEmails).toBe(4)
    })

    it('batchArchive should reduce total and unread counts', async () => {
      vi.mocked(emailApi.batchEmails).mockResolvedValue({ success: 1, failed: 0 })

      const store = useEmailStore()
      store.mailboxes = mockMailboxes.map((m) => ({ ...m }))
      store.currentMailboxId = 'mb-1'
      store.totalEmails = 3
      store.emails = [{ ...mockEmails[1]!, keywords: {} }, { ...mockEmails[0]! }]
      store.selectedIds = new Set(['em-2'])

      await store.batchArchive()

      expect(store.emails).toHaveLength(1)
      expect(store.totalEmails).toBe(2)
      expect(store.mailboxes[0]!.unreadEmails).toBe(2)
    })

    it('batchDelete should only update local state for successful ids', async () => {
      vi.mocked(emailApi.batchEmails).mockResolvedValue({
        success: 1,
        failed: 1,
        errors: ['em-2: forbidden'],
      })

      const store = useEmailStore()
      store.mailboxes = mockMailboxes.map((m) => ({ ...m }))
      store.currentMailboxId = 'mb-1'
      store.totalEmails = 3
      store.emails = [...mockEmails]
      store.selectedIds = new Set(['em-1', 'em-2'])

      await store.batchDelete()

      expect(store.emails.map((email) => email.id)).toEqual(['em-2', 'em-3'])
      expect(store.totalEmails).toBe(2)
      expect(store.mailboxes[0]!.unreadEmails).toBe(3)
    })

    it('batchMarkRead should only mark successful ids locally', async () => {
      vi.mocked(emailApi.batchEmails).mockResolvedValue({
        success: 1,
        failed: 1,
        errors: ['em-3: forbidden'],
      })

      const store = useEmailStore()
      store.mailboxes = mockMailboxes.map((m) => ({ ...m }))
      store.currentMailboxId = 'mb-1'
      store.emails = [
        { ...mockEmails[1]!, keywords: {} },
        { ...mockEmails[2]!, keywords: {} },
      ]
      store.selectedIds = new Set(['em-2', 'em-3'])

      await store.batchMarkRead()

      expect(store.emails[0]!.keywords?.['$seen']).toBe(true)
      expect(store.emails[1]!.keywords?.['$seen']).toBeUndefined()
      expect(store.mailboxes[0]!.unreadEmails).toBe(2)
    })
  })

  describe('thread', () => {
    it('should fetch thread emails', async () => {
      const threadData = {
        threadId: 't1',
        emails: [mockEmails[0], mockEmails[1]] as EmailDetail[],
      }
      vi.mocked(emailApi.getThread).mockResolvedValue(threadData)

      const store = useEmailStore()
      await store.fetchThread('em-1')

      expect(store.threadEmails).toHaveLength(2)
      expect(store.loadingThread).toBe(false)
    })

    it('should clear thread on error', async () => {
      vi.mocked(emailApi.getThread).mockRejectedValue(new Error('fail'))

      const store = useEmailStore()
      store.threadEmails = [{ id: 'old' } as EmailDetail]
      await store.fetchThread('em-1')

      expect(store.threadEmails).toEqual([])
    })
  })

  describe('reset', () => {
    it('should reset all state', () => {
      const store = useEmailStore()
      store.mailboxes = mockMailboxes
      store.emails = mockEmails
      store.selectedEmail = { id: 'x' } as EmailDetail
      store.focusedIndex = 2
      store.batchMode = true
      store.selectedIds = new Set(['em-1'])

      store.reset()

      expect(store.mailboxes).toEqual([])
      expect(store.emails).toEqual([])
      expect(store.selectedEmail).toBeNull()
      expect(store.focusedIndex).toBe(-1)
      expect(store.batchMode).toBe(false)
      expect(store.selectedIds.size).toBe(0)
      expect(store.threadEmails).toEqual([])
    })
  })
})
