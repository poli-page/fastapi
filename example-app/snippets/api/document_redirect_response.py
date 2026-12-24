from starlette.background import BackgroundTask
from starlette.responses import Response


class DocumentRedirectResponse(Response):
    def __init__(
        self,
        url: str,
        *,
        permanent: bool = False,
        background: BackgroundTask | None = None,
        headers: dict[str, str] | None = None,
    ) -> None: ...
