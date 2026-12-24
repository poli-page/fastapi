"""The code the docs show: `example-app/snippets/`.

Each snippet runs here, against the local mock API where it calls Poli Page. `README.md` links
to these files and the docs pages embed them, so none of those pages keeps a Python fence of
its own.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from mock_api import PDF, PDF_STEPS, mock_api
from poli_page import PoliPageError
from snippets import (
    client_access,
    error_handler_off,
    install,
    quick_start,
    rate_limit,
    responses,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCS_PAGES = "docs/src/content/docs"
PAGES = [
    "README.md",
    f"{DOCS_PAGES}/concepts/client-access.mdx",
    f"{DOCS_PAGES}/concepts/configuration.mdx",
    f"{DOCS_PAGES}/concepts/responses.mdx",
    f"{DOCS_PAGES}/getting-started/install.mdx",
    f"{DOCS_PAGES}/getting-started/quick-start.mdx",
]
#: A link of the README, or a `?raw` import of a docs page, to a file of the example app.
EXAMPLE_APP_FILE = re.compile(
    r"(?:https://github\.com/poli-page/fastapi/blob/main/example-app|@example-app)/([\w./-]+\.py)"
)


@pytest.mark.parametrize("page", PAGES)
def test_page_shows_snippet_files_instead_of_python_fences(page: str) -> None:
    text = (REPO_ROOT / page).read_text(encoding="utf-8")

    assert re.findall(r"^\s*(?:```|~~~)\s*(?:py|python|python3|pycon)\b", text, re.M) == []
    files = EXAMPLE_APP_FILE.findall(text)
    assert files, "no file of the example app is shown"
    assert [name for name in files if not (REPO_ROOT / "example-app" / name).is_file()] == []


@pytest.mark.parametrize(
    ("app", "handled"),
    [(install.app, True), (error_handler_off.app, False)],
    ids=["install", "error-handler-off"],
)
def test_setup_snippet_registers_the_error_handler_unless_turned_off(
    app: FastAPI, handled: bool
) -> None:
    assert (PoliPageError in app.exception_handlers) is handled


def _configuration() -> FastAPI:
    from snippets import configuration  # reads the environment when imported

    return configuration.app


_PDF_HEADER = "Content-Disposition"
_RATE_LIMITED: dict[str, Any] = {
    "status": 429,
    "headers": {"retry-after": "7"},
    "json": {"error": "RATE_LIMIT_EXCEEDED", "detail": "Too many requests."},
}
_PREVIEW: dict[str, Any] = {
    "status": 200,
    "headers": {"content-type": "text/html", "x-document-page-count": "1"},
    "text": "<h1>Invoice</h1>",
}


@pytest.mark.parametrize(
    ("load", "path", "api", "status", "header", "body"),
    [
        pytest.param(
            lambda: quick_start.app,
            "/invoice/INV-001.pdf",
            PDF_STEPS,
            200,
            (_PDF_HEADER, 'attachment; filename="invoice-INV-001.pdf"'),
            PDF,
            id="quick-start",
        ),
        pytest.param(
            lambda: client_access.app,
            "/welcome.pdf",
            PDF_STEPS,
            200,
            (_PDF_HEADER, 'attachment; filename="welcome.pdf"'),
            PDF,
            id="client-access",
        ),
        pytest.param(
            _configuration,
            "/health/poli-page",
            [],
            200,
            ("Content-Type", "application/json"),
            b'{"client":"PoliPage"}',
            id="configuration",
        ),
        pytest.param(
            lambda: responses.app,
            "/invoice.pdf",
            PDF_STEPS,
            200,
            (_PDF_HEADER, 'inline; filename="invoice-INV-001.pdf"'),
            PDF,
            id="responses-pdf",
        ),
        pytest.param(
            lambda: responses.app,
            "/invoice-stream.pdf",
            PDF_STEPS,
            200,
            (_PDF_HEADER, 'attachment; filename="invoice-INV-001.pdf"'),
            PDF,
            id="responses-stream",
        ),
        pytest.param(
            lambda: responses.app,
            "/documents/doc_abc123",
            [PDF_STEPS[0]],
            302,
            ("Location", "{origin}/storage/doc_abc123.pdf"),
            b"",
            id="responses-redirect",
        ),
        pytest.param(
            lambda: responses.app,
            "/documents/doc_abc123/preview",
            [_PREVIEW],
            200,
            ("Content-Type", "text/html; charset=utf-8"),
            b"<h1>Invoice</h1>",
            id="responses-preview",
        ),
        pytest.param(
            lambda: rate_limit.app,
            "/invoice/INV-001.pdf",
            [_RATE_LIMITED],
            429,
            ("Content-Type", "application/json"),
            b'{"retry_after":"7"}',
            id="rate-limited",
        ),
        pytest.param(
            lambda: rate_limit.app,
            "/invoice/INV-001.pdf",
            PDF_STEPS,
            200,
            (_PDF_HEADER, 'attachment; filename="invoice-INV-001.pdf"'),
            PDF,
            id="not-rate-limited",
        ),
    ],
)
def test_route_snippet_answers(
    load: Callable[[], FastAPI],
    path: str,
    api: list[dict[str, Any]],
    status: int,
    header: tuple[str, str],
    body: bytes,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with mock_api(api, monkeypatch) as server:
        monkeypatch.setenv("POLI_PAGE_MAX_RETRIES", "0")  # a 429 is answered at once
        with TestClient(load()) as client:
            response = client.get(path, follow_redirects=False)

    name, value = header
    assert response.status_code == status
    assert response.headers[name] == value.format(origin=server.origin)
    assert response.content == body
    assert len(server.requests) == len(api)
