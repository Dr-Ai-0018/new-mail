"""邮件相关的请求/响应模型"""

from pathlib import Path
from typing import Any

from pydantic import BaseModel, EmailStr, Field, field_validator


def _contains_header_control_chars(value: str) -> bool:
    return any(char in "\r\n" or ord(char) < 32 for char in value)


def sanitize_attachment_name(value: str) -> str:
    filename = Path(value).name.strip()
    if not filename:
        return "attachment.bin"
    sanitized = "".join(
        "_" if char in '<>:"/\\|?*' or ord(char) < 32 else char
        for char in filename
    )
    return sanitized[:255] or "attachment.bin"


ALLOWED_ATTACHMENT_TYPES = {
    "application/pdf",
    "application/zip",
    "application/msword",
    "application/vnd.ms-excel",
    "application/vnd.ms-powerpoint",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "image/gif",
    "image/jpeg",
    "image/png",
    "image/webp",
    "text/plain",
}


class EmailSchemaBase(BaseModel):
    model_config = {
        "populate_by_name": True,
        "extra": "ignore",
    }


class EmailRecipient(EmailSchemaBase):
    email: EmailStr
    name: str | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is not None and _contains_header_control_chars(value):
            raise ValueError("收件人名称不能包含控制字符")
        return value


class EmailSummary(EmailSchemaBase):
    """邮件列表项"""

    id: str
    thread_id: str | None = Field(None, alias="threadId")
    subject: str | None = None
    from_: list[EmailRecipient] | None = Field(None, alias="from")
    to: list[EmailRecipient] | None = None
    received_at: str | None = Field(None, alias="receivedAt")
    preview: str | None = None
    keywords: dict[str, bool] | None = None
    has_attachment: bool | None = Field(None, alias="hasAttachment")
    size: int | None = None


class EmailDetail(EmailSummary):
    """邮件详情"""

    cc: list[EmailRecipient] | None = None
    bcc: list[EmailRecipient] | None = None
    reply_to: list[EmailRecipient] | None = Field(None, alias="replyTo")
    sent_at: str | None = Field(None, alias="sentAt")
    body_values: dict | None = Field(None, alias="bodyValues")
    text_body: list[dict] | None = Field(None, alias="textBody")
    html_body: list[dict] | None = Field(None, alias="htmlBody")
    attachments: list[dict] | None = None


class MailboxInfo(EmailSchemaBase):
    """邮箱文件夹"""

    id: str
    name: str
    role: str | None = None
    total_emails: int | None = Field(None, alias="totalEmails")
    unread_emails: int | None = Field(None, alias="unreadEmails")
    sort_order: int | None = Field(None, alias="sortOrder")


class EmailListResponse(EmailSchemaBase):
    emails: list[EmailSummary]
    total: int


class MailboxListResponse(EmailSchemaBase):
    mailboxes: list[MailboxInfo]


class EmailDetailResponse(EmailSchemaBase):
    email: EmailDetail | None = None


class IdentityInfo(EmailSchemaBase):
    id: str
    name: str | None = None
    email: EmailStr
    reply_to: list[EmailRecipient] | None = Field(None, alias="replyTo")
    bcc: list[EmailRecipient] | None = None
    text_signature: str | None = Field(None, alias="textSignature")
    html_signature: str | None = Field(None, alias="htmlSignature")
    may_delete: bool | None = Field(None, alias="mayDelete")


class IdentityListResponse(EmailSchemaBase):
    identities: list[IdentityInfo]


class SendEmailRequest(EmailSchemaBase):
    to: list[EmailRecipient]
    cc: list[EmailRecipient] = Field(default_factory=list)
    bcc: list[EmailRecipient] = Field(default_factory=list)
    subject: str = Field(max_length=998)
    text_body: str = ""
    html_body: str = ""
    in_reply_to_id: str | None = None
    attachments: list["EmailAttachmentUpload"] = Field(default_factory=list)

    @field_validator("subject")
    @classmethod
    def validate_subject(cls, value: str) -> str:
        if _contains_header_control_chars(value):
            raise ValueError("邮件主题不能包含控制字符")
        return value


class SendEmailResponse(EmailSchemaBase):
    status: str
    email_id: str | None = None


class EmailAttachmentUpload(EmailSchemaBase):
    blob_id: str = Field(alias="blobId")
    name: str
    type: str = "application/octet-stream"
    size: int | None = None

    @field_validator("name")
    @classmethod
    def validate_attachment_name(cls, value: str) -> str:
        return sanitize_attachment_name(value)

    @field_validator("type")
    @classmethod
    def validate_attachment_type(cls, value: str) -> str:
        if value not in ALLOWED_ATTACHMENT_TYPES:
            raise ValueError("不支持的附件类型")
        return value


class AttachmentUploadResponse(EmailSchemaBase):
    blob_id: str = Field(alias="blobId")
    type: str
    size: int
    name: str


class JmapRawResponse(EmailSchemaBase):
    method_responses: list[list[Any]] = Field(default_factory=list, alias="methodResponses")
    session_state: str | None = Field(None, alias="sessionState")
    created_ids: dict[str, str] | None = Field(None, alias="createdIds")
