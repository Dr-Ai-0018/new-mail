import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { Mailbox, EmailSummary, EmailDetail } from '@/types'
import type { ListEmailsParams } from '@/api/emails'
import * as emailApi from '@/api/emails'
import { useUiStore } from '@/stores/ui'

export type FilterKey = 'all' | 'unread' | 'flagged' | 'attachments'

export const useEmailStore = defineStore('email', () => {
  const mailboxes = ref<Mailbox[]>([])
  const currentMailboxId = ref<string | null>(null)
  const currentFilter = ref<FilterKey>('all')
  const isStarredView = ref(false)
  const emails = ref<EmailSummary[]>([])
  const totalEmails = ref(0)
  const selectedEmail = ref<EmailDetail | null>(null)
  const focusedIndex = ref(-1)
  const selectedIds = ref<Set<string>>(new Set())
  const batchMode = ref(false)
  const loadingMailboxes = ref(false)
  const loadingEmails = ref(false)
  const loadingDetail = ref(false)
  const mailboxError = ref<string | null>(null)
  const emailError = ref<string | null>(null)
  const detailError = ref<string | null>(null)

  const currentMailbox = computed(() =>
    mailboxes.value.find((m) => m.id === currentMailboxId.value) ?? null,
  )

  const inboxUnread = computed(() => {
    const inbox = mailboxes.value.find((m) => m.role === 'inbox')
    return inbox?.unreadEmails ?? 0
  })

  function currentMailboxEntry() {
    if (!currentMailboxId.value) return null
    return mailboxes.value.find((m) => m.id === currentMailboxId.value) ?? null
  }

  function decrementCurrentMailboxUnreadIfNeeded(email: EmailSummary | EmailDetail | null | undefined) {
    if (!email || !currentMailboxId.value) return
    if (email.keywords?.['$seen']) return
    const mailbox = currentMailboxEntry()
    if (mailbox && mailbox.unreadEmails != null && mailbox.unreadEmails > 0) {
      mailbox.unreadEmails--
    }
  }

  function extractSuccessfulBatchIds(ids: string[], result: { success: number; failed: number; errors?: string[] }) {
    if (!result.failed || !result.errors?.length) {
      return ids
    }
    const failedIds = new Set(
      result.errors
        .map((item) => item.split(':', 1)[0]?.trim())
        .filter((item): item is string => !!item),
    )
    return ids.filter((id) => !failedIds.has(id))
  }

  function mailboxByRole(role: string): Mailbox | undefined {
    return mailboxes.value.find((m) => m.role === role)
  }

  async function fetchMailboxes() {
    loadingMailboxes.value = true
    mailboxError.value = null
    try {
      mailboxes.value = await emailApi.getMailboxes()
    } catch (error: unknown) {
      mailboxError.value = getErrorMessage(error, 'Unable to load mailboxes')
      mailboxes.value = []
      throw error
    } finally {
      loadingMailboxes.value = false
    }
  }

  async function selectMailbox(mailboxId: string) {
    currentMailboxId.value = mailboxId
    isStarredView.value = false
    currentFilter.value = 'all'
    selectedEmail.value = null
    await fetchEmails()
  }

  async function selectStarred() {
    currentMailboxId.value = null
    isStarredView.value = true
    currentFilter.value = 'all'
    selectedEmail.value = null
    await fetchEmails()
  }

  async function setFilter(filter: FilterKey) {
    currentFilter.value = filter
    selectedEmail.value = null
    await fetchEmails()
  }

  function buildListParams(limit: number, position: number): ListEmailsParams {
    const params: ListEmailsParams = { limit, position }
    if (isStarredView.value) {
      params.flagged = true
    } else if (currentMailboxId.value) {
      params.mailboxId = currentMailboxId.value
    }
    if (currentFilter.value === 'unread') params.unread = true
    if (currentFilter.value === 'flagged') params.flagged = true
    if (currentFilter.value === 'attachments') params.hasAttachment = true
    return params
  }

  const hasMore = computed(() => emails.value.length < totalEmails.value)
  const loadingMore = ref(false)
  let threadRequestSeq = 0

  async function fetchEmails(limit = 50, position = 0) {
    if (!currentMailboxId.value && !isStarredView.value) return
    loadingEmails.value = true
    emailError.value = null
    try {
      const data = await emailApi.listEmails(buildListParams(limit, position))
      emails.value = data.emails
      totalEmails.value = data.total
    } catch (error: unknown) {
      emailError.value = getErrorMessage(error, 'Unable to load emails')
      emails.value = []
      totalEmails.value = 0
      throw error
    } finally {
      loadingEmails.value = false
    }
  }

  async function loadMoreEmails(limit = 50) {
    if ((!currentMailboxId.value && !isStarredView.value) || !hasMore.value || loadingMore.value) return
    loadingMore.value = true
    try {
      const data = await emailApi.listEmails(buildListParams(limit, emails.value.length))
      emails.value = [...emails.value, ...data.emails]
      totalEmails.value = data.total
    } catch {
      // 加载更多失败不覆盖已有数据
    } finally {
      loadingMore.value = false
    }
  }

  async function fetchEmailDetail(emailId: string) {
    loadingDetail.value = true
    detailError.value = null
    threadEmails.value = []
    try {
      selectedEmail.value = await emailApi.getEmail(emailId)
      // 异步加载线程（不阻塞详情展示）
      fetchThread(emailId)
    } catch (error: unknown) {
      detailError.value = getErrorMessage(error, 'Unable to load email')
      selectedEmail.value = null
      throw error
    } finally {
      loadingDetail.value = false
    }
  }

  async function markEmailRead(emailId: string) {
    const email = emails.value.find((e) => e.id === emailId)
    const wasUnread = email && !email.keywords?.['$seen']
    await emailApi.markRead(emailId)
    if (email) {
      if (!email.keywords) email.keywords = {}
      email.keywords['$seen'] = true
    }
    if (wasUnread && currentMailboxId.value) {
      const mb = mailboxes.value.find((m) => m.id === currentMailboxId.value)
      if (mb && mb.unreadEmails != null && mb.unreadEmails > 0) {
        mb.unreadEmails--
      }
    }
  }

  async function deleteSelectedEmail() {
    if (!selectedEmail.value) return
    const id = selectedEmail.value.id
    const listEmail = emails.value.find((e) => e.id === id)
    await emailApi.deleteEmail(id)
    emails.value = emails.value.filter((e) => e.id !== id)
    selectedEmail.value = null
    totalEmails.value = Math.max(0, totalEmails.value - 1)
    decrementCurrentMailboxUnreadIfNeeded(listEmail)
    useUiStore().closeTab(id)
  }

  async function deleteEmailById(emailId: string) {
    const listEmail = emails.value.find((e) => e.id === emailId)
    await emailApi.deleteEmail(emailId)
    emails.value = emails.value.filter((e) => e.id !== emailId)
    if (selectedEmail.value?.id === emailId) {
      selectedEmail.value = null
    }
    totalEmails.value = Math.max(0, totalEmails.value - 1)
    decrementCurrentMailboxUnreadIfNeeded(listEmail)
    useUiStore().closeTab(emailId)
  }

  async function toggleStar(emailId: string) {
    const email = emails.value.find((e) => e.id === emailId)
    if (!email) return
    const isStarred = !!email.keywords?.['$flagged']
    if (isStarred) {
      await emailApi.unstarEmail(emailId)
      if (email.keywords) delete email.keywords['$flagged']
    } else {
      await emailApi.starEmail(emailId)
      if (!email.keywords) email.keywords = {}
      email.keywords['$flagged'] = true
    }
    if (selectedEmail.value?.id === emailId) {
      if (!selectedEmail.value.keywords) selectedEmail.value.keywords = {}
      if (isStarred) {
        delete selectedEmail.value.keywords['$flagged']
      } else {
        selectedEmail.value.keywords['$flagged'] = true
      }
    }
  }

  async function archiveEmail(emailId: string) {
    const listEmail = emails.value.find((e) => e.id === emailId)
    const shouldRefreshMailboxes = !mailboxByRole('archive')
    await emailApi.archiveEmail(emailId)
    emails.value = emails.value.filter((e) => e.id !== emailId)
    if (selectedEmail.value?.id === emailId) {
      selectedEmail.value = null
    }
    totalEmails.value = Math.max(0, totalEmails.value - 1)
    decrementCurrentMailboxUnreadIfNeeded(listEmail)
    useUiStore().closeTab(emailId)
    if (shouldRefreshMailboxes) {
      await fetchMailboxes().catch(() => undefined)
    }
  }

  // ── 线程 ──────────────────────────────

  const threadEmails = ref<EmailDetail[]>([])
  const loadingThread = ref(false)

  async function fetchThread(emailId: string) {
    const requestId = ++threadRequestSeq
    loadingThread.value = true
    threadEmails.value = []
    try {
      const data = await emailApi.getThread(emailId)
      const allowApply = !selectedEmail.value || selectedEmail.value.id === emailId
      if (requestId === threadRequestSeq && allowApply) {
        threadEmails.value = data.emails
      }
    } catch {
      const allowApply = !selectedEmail.value || selectedEmail.value.id === emailId
      if (requestId === threadRequestSeq && allowApply) {
        threadEmails.value = []
      }
    } finally {
      if (requestId === threadRequestSeq) {
        loadingThread.value = false
      }
    }
  }

  // ── 键盘导航 ──────────────────────────────

  /** 聚焦下一封（j） */
  function focusNext() {
    if (emails.value.length === 0) return
    focusedIndex.value = Math.min(focusedIndex.value + 1, emails.value.length - 1)
  }

  /** 聚焦上一封（k） */
  function focusPrev() {
    if (emails.value.length === 0) return
    focusedIndex.value = Math.max(focusedIndex.value - 1, 0)
  }

  /** 打开当前聚焦的邮件（Enter / o） */
  async function openFocused() {
    if (emails.value.length === 0) return

    // 初次进入邮箱时 focusedIndex 为 -1。此时 Enter / o 应把第一封邮件
    // 作为隐式焦点，而不是静默无响应；后续仍沿用 j/k 建立的显式焦点。
    if (focusedIndex.value < 0 || focusedIndex.value >= emails.value.length) {
      focusedIndex.value = 0
    }
    const email = emails.value[focusedIndex.value]
    if (!email) return
    await fetchEmailDetail(email.id)
    if (!email.keywords?.['$seen']) {
      markEmailRead(email.id)
    }
  }

  /** 切换当前邮件已读/未读（u） */
  async function toggleUnread() {
    const target = selectedEmail.value ?? emails.value[focusedIndex.value]
    if (!target) return
    const id = 'id' in target ? target.id : ''
    if (!id) return
    const email = emails.value.find((e) => e.id === id)
    if (!email) return

    const isSeen = !!email.keywords?.['$seen']
    if (isSeen) {
      await emailApi.markUnread(id)
      if (email.keywords) delete email.keywords['$seen']
      // 更新 mailbox 未读数
      if (currentMailboxId.value) {
        const mb = mailboxes.value.find((m) => m.id === currentMailboxId.value)
        if (mb && mb.unreadEmails != null) mb.unreadEmails++
      }
    } else {
      await emailApi.markRead(id)
      if (!email.keywords) email.keywords = {}
      email.keywords['$seen'] = true
      if (currentMailboxId.value) {
        const mb = mailboxes.value.find((m) => m.id === currentMailboxId.value)
        if (mb && mb.unreadEmails != null && mb.unreadEmails > 0) mb.unreadEmails--
      }
    }
    // 同步 detail
    if (selectedEmail.value?.id === id) {
      if (!selectedEmail.value.keywords) selectedEmail.value.keywords = {}
      if (isSeen) {
        delete selectedEmail.value.keywords['$seen']
      } else {
        selectedEmail.value.keywords['$seen'] = true
      }
    }
  }

  /** 获取当前操作目标邮件 ID（detail 优先，否则 focused） */
  function activeEmailId(): string | null {
    return selectedEmail.value?.id ?? emails.value[focusedIndex.value]?.id ?? null
  }

  // ── 批量操作 ──────────────────────────────

  function toggleBatchMode() {
    batchMode.value = !batchMode.value
    if (!batchMode.value) selectedIds.value.clear()
  }

  function toggleSelect(emailId: string) {
    const s = selectedIds.value
    if (s.has(emailId)) {
      s.delete(emailId)
    } else {
      s.add(emailId)
    }
    // 触发 reactivity（Set 是引用类型）
    selectedIds.value = new Set(s)
  }

  function selectAll() {
    if (selectedIds.value.size === emails.value.length) {
      selectedIds.value = new Set()
    } else {
      selectedIds.value = new Set(emails.value.map((e) => e.id))
    }
  }

  const selectedCount = computed(() => selectedIds.value.size)

  async function batchDelete() {
    const ids = [...selectedIds.value]
    const selectedSet = new Set(ids)
    const affectedEmails = emails.value.filter((e) => selectedSet.has(e.id))
    const result = await emailApi.batchEmails({ ids, action: 'delete' })
    const successfulIds = new Set(extractSuccessfulBatchIds(ids, result))
    emails.value = emails.value.filter((e) => !successfulIds.has(e.id))
    if (selectedEmail.value && successfulIds.has(selectedEmail.value.id)) {
      selectedEmail.value = null
    }
    totalEmails.value = Math.max(0, totalEmails.value - result.success)
    const unreadRemoved = affectedEmails.filter((e) => successfulIds.has(e.id) && !e.keywords?.['$seen']).length
    const mailbox = currentMailboxEntry()
    if (mailbox && mailbox.unreadEmails != null) {
      mailbox.unreadEmails = Math.max(0, mailbox.unreadEmails - unreadRemoved)
    }
    const ui = useUiStore()
    for (const id of successfulIds) {
      ui.closeTab(id)
    }
    selectedIds.value = new Set()
  }

  async function batchStar() {
    const ids = [...selectedIds.value]
    const result = await emailApi.batchEmails({ ids, action: 'star' })
    const successfulIds = new Set(extractSuccessfulBatchIds(ids, result))
    for (const e of emails.value) {
      if (successfulIds.has(e.id)) {
        if (!e.keywords) e.keywords = {}
        e.keywords['$flagged'] = true
      }
    }
  }

  async function batchArchive() {
    const ids = [...selectedIds.value]
    const selectedSet = new Set(ids)
    const affectedEmails = emails.value.filter((e) => selectedSet.has(e.id))
    const shouldRefreshMailboxes = !mailboxByRole('archive')
    const result = await emailApi.batchEmails({ ids, action: 'archive' })
    const successfulIds = new Set(extractSuccessfulBatchIds(ids, result))
    emails.value = emails.value.filter((e) => !successfulIds.has(e.id))
    if (selectedEmail.value && successfulIds.has(selectedEmail.value.id)) {
      selectedEmail.value = null
    }
    totalEmails.value = Math.max(0, totalEmails.value - result.success)
    const unreadRemoved = affectedEmails.filter((e) => successfulIds.has(e.id) && !e.keywords?.['$seen']).length
    const mailbox = currentMailboxEntry()
    if (mailbox && mailbox.unreadEmails != null) {
      mailbox.unreadEmails = Math.max(0, mailbox.unreadEmails - unreadRemoved)
    }
    const ui = useUiStore()
    for (const id of successfulIds) {
      ui.closeTab(id)
    }
    if (shouldRefreshMailboxes) {
      await fetchMailboxes().catch(() => undefined)
    }
    selectedIds.value = new Set()
  }

  async function batchMarkRead() {
    const ids = [...selectedIds.value]
    const result = await emailApi.batchEmails({ ids, action: 'read' })
    const successfulIds = new Set(extractSuccessfulBatchIds(ids, result))
    const changedUnread = emails.value.filter((e) => successfulIds.has(e.id) && !e.keywords?.['$seen']).length
    for (const e of emails.value) {
      if (successfulIds.has(e.id)) {
        if (!e.keywords) e.keywords = {}
        e.keywords['$seen'] = true
      }
    }
    const mailbox = currentMailboxEntry()
    if (mailbox && mailbox.unreadEmails != null) {
      mailbox.unreadEmails = Math.max(0, mailbox.unreadEmails - changedUnread)
    }
  }

  async function batchMarkUnread() {
    const ids = [...selectedIds.value]
    const result = await emailApi.batchEmails({ ids, action: 'unread' })
    const successfulIds = new Set(extractSuccessfulBatchIds(ids, result))
    const changedRead = emails.value.filter((e) => successfulIds.has(e.id) && !!e.keywords?.['$seen']).length
    for (const e of emails.value) {
      if (successfulIds.has(e.id) && e.keywords) {
        delete e.keywords['$seen']
      }
    }
    const mailbox = currentMailboxEntry()
    if (mailbox && mailbox.unreadEmails != null) {
      mailbox.unreadEmails += changedRead
    }
  }

  function reset() {
    mailboxes.value = []
    currentMailboxId.value = null
    currentFilter.value = 'all'
    isStarredView.value = false
    emails.value = []
    totalEmails.value = 0
    selectedEmail.value = null
    mailboxError.value = null
    emailError.value = null
    detailError.value = null
    focusedIndex.value = -1
    selectedIds.value = new Set()
    batchMode.value = false
    threadEmails.value = []
    loadingThread.value = false
    threadRequestSeq += 1
  }

  function getErrorMessage(error: unknown, fallback: string): string {
    if (typeof error === 'object' && error && 'message' in error) {
      const message = (error as { message?: string }).message
      if (message) return message
    }
    return fallback
  }

  return {
    mailboxes,
    currentMailboxId,
    currentFilter,
    isStarredView,
    emails,
    totalEmails,
    selectedEmail,
    loadingMailboxes,
    loadingEmails,
    loadingDetail,
    mailboxError,
    emailError,
    detailError,
    currentMailbox,
    inboxUnread,
    mailboxByRole,
    fetchMailboxes,
    selectMailbox,
    selectStarred,
    setFilter,
    hasMore,
    loadingMore,
    fetchEmails,
    loadMoreEmails,
    fetchEmailDetail,
    markEmailRead,
    deleteSelectedEmail,
    deleteEmailById,
    toggleStar,
    archiveEmail,
    threadEmails,
    loadingThread,
    fetchThread,
    focusedIndex,
    focusNext,
    focusPrev,
    openFocused,
    toggleUnread,
    activeEmailId,
    selectedIds,
    batchMode,
    toggleBatchMode,
    toggleSelect,
    selectAll,
    selectedCount,
    batchDelete,
    batchStar,
    batchArchive,
    batchMarkRead,
    batchMarkUnread,
    reset,
  }
})
