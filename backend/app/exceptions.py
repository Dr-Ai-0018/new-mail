"""应用异常定义"""


class StalwartError(Exception):
    """Stalwart 邮件服务器错误"""

    def __init__(self, message: str, status_code: int = 502, detail: dict | None = None):
        self.message = message
        self.status_code = status_code
        self.detail = detail
        super().__init__(message)


class JMAPError(StalwartError):
    """JMAP 协议错误"""


class DevApiError(Exception):
    """Stable developer API error contract."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 401,
        headers: dict[str, str] | None = None,
    ):
        self.code = code
        self.message = message
        self.status_code = status_code
        self.headers = headers or {}
        super().__init__(message)

