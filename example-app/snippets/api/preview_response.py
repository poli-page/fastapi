from starlette.background import BackgroundTask
from starlette.responses import Response


class PreviewResponse(Response):
    def __init__(
        self,
        content: str,
        *,
        status_code: int = 200,
        background: BackgroundTask | None = None,
        headers: dict[str, str] | None = None,
    ) -> None: ...
