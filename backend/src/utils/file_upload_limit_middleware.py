import re

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from core.exceptions import FileTooLargeError

MULTIPART_OVERHEAD_BYTES = 64 * 1024
_UPLOAD_PATH = re.compile(r"/api/workspaces/[^/]+/files/?")
_LIMIT_MESSAGE = "Превышен допустимый размер файла"


class FileUploadLimitMiddleware:
    def __init__(self, app: ASGIApp, max_file_bytes: int) -> None:
        self._app = app
        self._max_body_bytes = max_file_bytes + MULTIPART_OVERHEAD_BYTES

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        if scope["method"] != "POST" or _UPLOAD_PATH.fullmatch(scope["path"]) is None:
            await self._app(scope, receive, send)
            return

        for name, value in scope.get("headers", []):
            if name == b"content-length" and value.isdigit():
                normalized = value.lstrip(b"0") or b"0"
                maximum = str(self._max_body_bytes).encode("ascii")
                if len(normalized) > len(maximum) or (len(normalized) == len(maximum) and normalized > maximum):
                    response = JSONResponse(status_code=413, content={"detail": _LIMIT_MESSAGE})
                    await response(scope, receive, send)
                    return

        received_bytes = 0

        async def receive_limited() -> Message:
            nonlocal received_bytes
            message = await receive()
            if message["type"] == "http.request":
                received_bytes += len(message.get("body", b""))
                if received_bytes > self._max_body_bytes:
                    raise FileTooLargeError(_LIMIT_MESSAGE)
            return message

        await self._app(scope, receive_limited, send)
