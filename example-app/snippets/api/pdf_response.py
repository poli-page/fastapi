from starlette.background import BackgroundTask
from starlette.responses import Response


class PdfResponse(Response):
    def __init__(
        self,
        content: bytes,
        *,
        status_code: int = 200,
        filename: str = "document.pdf",
        inline: bool = False,
        background: BackgroundTask | None = None,
        headers: dict[str, str] | None = None,
    ) -> None: ...
