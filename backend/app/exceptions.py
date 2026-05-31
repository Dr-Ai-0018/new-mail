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

