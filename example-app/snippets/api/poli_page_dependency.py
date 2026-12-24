from poli_page import PoliPage

from poli_page_fastapi import PoliPageSettings


class PoliPageDependency:
    def __init__(
        self,
        *,
        settings: PoliPageSettings | None = None,
        client: PoliPage | None = None,
    ) -> None: ...
    def __call__(self) -> PoliPage: ...
    def close(self) -> None: ...
