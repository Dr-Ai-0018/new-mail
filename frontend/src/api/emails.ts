import { api } from './client'
import type { Mailbox, EmailSummary, EmailDetail, Identity, AttachmentUpload } from '@/types'

export async function getMailboxes(): Promise<Mailbox[]> {
  const data = await api.get<{ mailboxes: Mailbox[] }>('/emails/mailboxes')
  return data.mailboxes
}

export interface ListEmailsParams {
  mailboxId?: string
  limit?: number
  position?: number
  flagged?: boolean
  unread?: boolean
  hasAttachment?: boolean
}

export async function listEmails(params: ListEmailsParams): Promise<{ emails: EmailSummary[]; total: number }> {
  const qs = new URLSearchParams()
  if (params.mailboxId) qs.set('mailbox_id', params.mailboxId)
  if (params.limit != null) qs.set('limit', String(params.limit))
  if (params.position != null) qs.set('position', String(params.position))
  if (params.flagged != null) qs.set('flagged', String(params.flagged))
  if (params.unread != null) qs.set('unread', String(params.unread))
  if (params.hasAttachment != null) qs.set('hasAttachment', String(params.hasAttachment))
  return api.get(`/emails/list?${qs.toString()}`)
}

export async function getEmail(emailId: string): Promise<EmailDetail> {
  const data = await api.get<{ email: EmailDetail }>(`/emails/${encodeURIComponent(emailId)}`)
  return data.email
}

export async function searchEmails(
  query: string,
  limit = 50,
): Promise<{ emails: EmailSummary[]; total: number }> {
  return api.post(`/emails/search?query=${encodeURIComponent(query)}&limit=${limit}`)
}

export async function markRead(emailId: string) {
  return api.patch(`/emails/${encodeURIComponent(emailId)}/read`)
}

export async function markUnread(emailId: string) {
  return api.patch(`/emails/${encodeURIComponent(emailId)}/unread`)
}

export async function moveEmail(emailId: string, fromMailbox: string, toMailbox: string) {
  return api.patch(
    `/emails/${encodeURIComponent(emailId)}/move?from_mailbox=${encodeURIComponent(fromMailbox)}&to_mailbox=${encodeURIComponent(toMailbox)}`,
  )
}

export async function deleteEmail(emailId: string) {
  return api.delete(`/emails/${encodeURIComponent(emailId)}`)
}

export async function starEmail(emailId: string) {
  return api.patch(`/emails/${encodeURIComponent(emailId)}/star`)
}

export async function unstarEmail(emailId: string) {
  return api.patch(`/emails/${encodeURIComponent(emailId)}/unstar`)
}

export async function archiveEmail(emailId: string) {
  return api.patch(`/emails/${encodeURIComponent(emailId)}/archive`)
}

export async function getIdentities(): Promise<Identity[]> {
  const data = await api.get<{ identities: Identity[] }>('/emails/identities')
  return data.identities
}

export interface SendEmailPayload {
  to: Array<{ email: string; name?: string }>
  cc?: Array<{ email: string; name?: string }>
  bcc?: Array<{ email: string; name?: string }>
  subject: string
  text_body?: string
  html_body?: string
  in_reply_to_id?: string
  attachments?: AttachmentUpload[]
}

export interface SendEmailResponse {
  status: 'sent' | 'queued'
  email_id?: string | null
  outboxId?: string | null
  sendAt?: string | null
}

export async function sendEmail(payload: SendEmailPayload): Promise<SendEmailResponse> {
  return api.post('/emails/send', payload)
}

export interface CancelOutboxResponse {
  status: 'cancelled'
  outboxId: string
  message: {
    to: Array<{ email: string; name?: string }>
    cc: Array<{ email: string; name?: string }>
    bcc: Array<{ email: string; name?: string }>
    subject: string
    textBody: string
    htmlBody: string
  }
}

/** 撤回延迟队列里的邮件;已真实发出时后端返回 409 */
export async function cancelOutbox(outboxId: string): Promise<CancelOutboxResponse> {
  return api.post(`/emails/outbox/${encodeURIComponent(outboxId)}/cancel`)
}

export interface SaveDraftPayload {
  to?: Array<{ email: string; name?: string }>
  cc?: Array<{ email: string; name?: string }>
  bcc?: Array<{ email: string; name?: string }>
  subject?: string
  text_body?: string
  html_body?: string
  attachments?: AttachmentUpload[]
}

/** 把半成品邮件保存到服务端 Drafts 文件夹，返回 draftId */
export async function saveDraft(payload: SaveDraftPayload): Promise<{ draftId: string }> {
  return api.post('/emails/drafts', payload)
}

/** 上传附件到 JMAP blob，返回 blobId/type/size/name */
export async function uploadAttachment(file: File): Promise<AttachmentUpload> {
  const form = new FormData()
  form.append('file', file)
  return api.request<AttachmentUpload>('/emails/attachments/upload', {
    method: 'POST',
    body: form,
  })
}

/** 获取附件下载 URL（流式下载由浏览器处理） */
export function getAttachmentUrl(emailId: string, blobId: string): string {
  return `/api/v1/emails/${encodeURIComponent(emailId)}/attachments/${encodeURIComponent(blobId)}`
}

// ── 线程 ──────────────────────────────

export interface ThreadResponse {
  threadId: string
  emails: EmailDetail[]
}

export async function getThread(emailId: string): Promise<ThreadResponse> {
  return api.get(`/emails/threads/${encodeURIComponent(emailId)}`)
}

// ── 批量操作 ──────────────────────────────

export type BatchAction = 'read' | 'unread' | 'delete' | 'star' | 'unstar' | 'archive' | 'move'

export interface BatchRequest {
  ids: string[]
  action: BatchAction
  targetMailboxId?: string
}

export interface BatchResponse {
  success: number
  failed: number
  errors?: string[]
}

export async function batchEmails(req: BatchRequest): Promise<BatchResponse> {
  return api.post('/emails/batch', {
    ids: req.ids,
    action: req.action,
    target_mailbox_id: req.targetMailboxId,
  })
}

// ── 过滤规则 ──────────────────────────────

export interface FilterCondition {
  field: 'from' | 'to' | 'cc' | 'bcc' | 'subject'
  operator: 'contains' | 'is'
  value: string
}

export interface FilterAction {
  type: 'move' | 'discard' | 'keep' | 'markRead' | 'markUnread' | 'star' | 'unstar' | 'stop'
  value?: string
}

export interface FilterRule {
  id: string
  name: string
  conditions: FilterCondition[]
  actions: FilterAction[]
  enabled: boolean
  priority: number
}

export interface FilterRulePayload {
  name: string
  conditions: FilterCondition[]
  actions: FilterAction[]
  enabled?: boolean
  priority?: number
}

export async function getFilters(): Promise<{ filters: FilterRule[] }> {
  return api.get('/emails/filters')
}

export async function createFilter(payload: FilterRulePayload): Promise<{ filter: FilterRule }> {
  return api.post('/emails/filters', payload)
}

export async function updateFilter(filterId: string, payload: FilterRulePayload): Promise<{ filter: FilterRule }> {
  return api.patch(`/emails/filters/${encodeURIComponent(filterId)}`, payload)
}

export async function deleteFilter(filterId: string): Promise<void> {
  return api.delete(`/emails/filters/${encodeURIComponent(filterId)}`)
}
