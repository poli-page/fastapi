from collections.abc import AsyncIterator, Iterator
from contextlib import AbstractContextManager

from starlette.background import BackgroundTask
from starlette.responses import StreamingResponse


class PdfStreamResponse(StreamingResponse):
    def __init__(
        self,
        content: AbstractContextManager[Iterator[bytes]] | Iterator[bytes] | AsyncIterator[bytes],
        *,
        status_code: int = 200,
        filename: str = "document.pdf",
        inline: bool = False,
        background: BackgroundTask | None = None,
        headers: dict[str, str] | None = None,
    ) -> None: ...
