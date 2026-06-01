import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { Mailbox, EmailSummary, EmailDetail } from '@/types'
import type { ListEmailsParams } from '@/api/emails'
import * as emailApi from '@/api/emails'

export type FilterKey = 'all' | 'unread' | 'flagged' | 'attachments'

export const useEmailStore = defineStore('email', () => {
  const mailboxes = ref<Mailbox[]>([])
  const currentMailboxId = ref<string | null>(null)
  const currentFilter = ref<FilterKey>('all')
  const isStarredView = ref(false)
  const emails = ref<EmailSummary[]>([])
  const totalEmails = ref(0)
  const selectedEmail = ref<EmailDetail | null>(null)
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
    try {
      selectedEmail.value = await emailApi.getEmail(emailId)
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
    await emailApi.deleteEmail(id)
    emails.value = emails.value.filter((e) => e.id !== id)
    selectedEmail.value = null
  }

  async function deleteEmailById(emailId: string) {
    await emailApi.deleteEmail(emailId)
    emails.value = emails.value.filter((e) => e.id !== emailId)
    if (selectedEmail.value?.id === emailId) {
      selectedEmail.value = null
    }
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
    await emailApi.archiveEmail(emailId)
    emails.value = emails.value.filter((e) => e.id !== emailId)
    if (selectedEmail.value?.id === emailId) {
      selectedEmail.value = null
    }
  }

  function reset() {
    mailboxes.value = []
    currentMailboxId.value = null
    emails.value = []
    totalEmails.value = 0
    selectedEmail.value = null
    mailboxError.value = null
    emailError.value = null
    detailError.value = null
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
    reset,
  }
})
