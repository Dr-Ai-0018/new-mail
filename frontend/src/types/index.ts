export interface User {
  id: number
  username: string
  email: string
  display_name: string
  is_active: boolean
  is_admin: boolean
}

export interface TokenResponse {
  access_token: string
  refresh_token: string
  token_type: string
}

export interface EmailRecipient {
  email: string
  name?: string | null
}

export interface EmailSummary {
  id: string
  threadId?: string | null
  subject?: string | null
  from?: EmailRecipient[] | null
  to?: EmailRecipient[] | null
  receivedAt?: string | null
  preview?: string | null
  keywords?: Record<string, boolean> | null
  hasAttachment?: boolean | null
  size?: number | null
}

export interface EmailDetail extends EmailSummary {
  cc?: EmailRecipient[] | null
  bcc?: EmailRecipient[] | null
  replyTo?: EmailRecipient[] | null
  sentAt?: string | null
  bodyValues?: Record<string, { value: string }> | null
  textBody?: Array<{ partId: string; type: string }> | null
  htmlBody?: Array<{ partId: string; type: string }> | null
  attachments?: Array<{
    blobId: string
    name?: string | null
    type?: string | null
    size?: number | null
  }> | null
}

export interface Mailbox {
  id: string
  name: string
  role?: string | null
  totalEmails?: number | null
  unreadEmails?: number | null
  sortOrder?: number | null
}

export interface Identity {
  id: string
  name?: string | null
  email: string
}

export interface ApiError {
  error: string
  message: string
  detail?: Record<string, unknown> | null
}

/** 上传附件后的返回结构，也用于发送邮件时携带 */
export interface AttachmentUpload {
  blobId: string
  name: string
  type: string
  size: number
}

export type NavMode = 'dock' | 'sidebar'
export type ThemeMode = 'light' | 'dark'

export interface NavItem {
  key: string
  label: string
  icon: string
  role?: string
  badge?: number
}
