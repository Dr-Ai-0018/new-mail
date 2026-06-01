import { api } from './client'
import type { Mailbox, EmailSummary, EmailDetail, Identity, AttachmentUpload } from '@/types'

export async function getMailboxes(): Promise<Mailbox[]> {
  const data = await api.get<{ mailboxes: Mailbox[] }>('/emails/mailboxes')
  return data.mailboxes
}

export async function listEmails(
  mailboxId: string,
  limit = 50,
  position = 0,
): Promise<{ emails: EmailSummary[]; total: number }> {
  return api.get(`/emails/list?mailbox_id=${encodeURIComponent(mailboxId)}&limit=${limit}&position=${position}`)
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

export async function sendEmail(payload: SendEmailPayload) {
  return api.post('/emails/send', payload)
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
