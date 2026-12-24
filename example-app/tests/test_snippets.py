"""The code the docs show: `example-app/snippets/`.

Each snippet runs here, against the local mock API where it calls Poli Page. `README.md` links
to these files and the docs pages embed them, so none of those pages keeps a Python fence of
its own. The exception is `snippets/api/`, the signatures of the API page: they are not run but
compared with the package's source.
"""

from __future__ import annotations

import ast
import importlib
import logging
import re
import sys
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

import poli_page_fastapi

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCS_PAGES = "docs/src/content/docs"
PAGES = [
    "README.md",
    f"{DOCS_PAGES}/concepts/client-access.mdx",
    f"{DOCS_PAGES}/concepts/configuration.mdx",
    f"{DOCS_PAGES}/concepts/responses.mdx",
    f"{DOCS_PAGES}/getting-started/install.mdx",
    f"{DOCS_PAGES}/getting-started/quick-start.mdx",
    f"{DOCS_PAGES}/production/errors.mdx",
    f"{DOCS_PAGES}/production/observability.mdx",
    f"{DOCS_PAGES}/production/testing.mdx",
    f"{DOCS_PAGES}/reference/api.mdx",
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


def test_testing_snippet_passes_against_the_quick_start_app(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "main", quick_start)  # its `from main import app`
    from snippets import testing

    tests = [value for name, value in vars(testing).items() if name.startswith("test_")]
    assert tests
    for test in tests:
        test()


_NOT_FOUND: dict[str, Any] = {
    "status": 404,
    "json": {"error": "TEMPLATE_NOT_FOUND", "detail": "Template not found."},
}
_UNAVAILABLE: dict[str, Any] = {
    "status": 503,
    "headers": {"retry-after": "0"},
    "json": {"error": "INTERNAL_ERROR", "detail": "Try again."},
}


@pytest.mark.parametrize(
    ("api", "status", "logged"),
    [
        pytest.param(PDF_STEPS, 200, [], id="rendered"),
        pytest.param([_UNAVAILABLE, *PDF_STEPS], 200, ["retry 2 in "], id="retried"),
        pytest.param([_NOT_FOUND], 404, ["TEMPLATE_NOT_FOUND request_id=-: "], id="failed"),
    ],
)
def test_observability_snippet_logs_retries_and_failures(
    api: list[dict[str, Any]],
    status: int,
    logged: list[str],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with mock_api(api, monkeypatch) as server:
        # The snippet builds its client when imported, so import it anew for each mock.
        sys.modules.pop("snippets.observability", None)
        observability = importlib.import_module("snippets.observability")
        with caplog.at_level(logging.WARNING), TestClient(observability.app) as client:
            response = client.get("/welcome.pdf")

    # The SDK logs on the same `poli_page` logger: keep the lines of the hooks.
    messages = [r.getMessage() for r in caplog.records if r.filename == "observability.py"]
    assert response.status_code == status
    assert len(messages) == len(logged)
    assert all(m.startswith(start) for m, start in zip(messages, logged, strict=True))
    assert len(server.requests) == len(api)


def _declarations(body: list[ast.stmt], owner: str = "") -> dict[str, str]:
    """`name` or `Class.name` to what it declares.

    A class gives its bases, a function its signature, an annotated name its annotation. The
    value of an annotated name is left out: the settings' defaults are `Field(...)` calls in the
    source, which the API page does not show.
    """
    found: dict[str, str] = {}
    for node in body:
        if isinstance(node, ast.ClassDef):
            found[owner + node.name] = ", ".join(ast.unparse(base) for base in node.bases)
            found |= _declarations(node.body, f"{node.name}.")
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            node.body = []  # the signature and its decorators only
            found[owner + node.name] = ast.unparse(node)
        elif isinstance(node, ast.AnnAssign):
            found[owner + ast.unparse(node.target)] = ast.unparse(node.annotation)
    return found


def _declarations_of(files: list[Path]) -> dict[str, str]:
    found: dict[str, str] = {}
    for file in files:
        found |= _declarations(ast.parse(file.read_text(encoding="utf-8")).body)
    return found


def test_api_page_shows_the_signatures_of_every_export() -> None:
    stubs = sorted((REPO_ROOT / "example-app/snippets/api").glob("*.py"))
    page = (REPO_ROOT / DOCS_PAGES / "reference/api.mdx").read_text(encoding="utf-8")
    assert sorted(EXAMPLE_APP_FILE.findall(page)) == [f"snippets/api/{s.name}" for s in stubs]

    shown = _declarations_of(stubs)
    exports = set(poli_page_fastapi.__all__) - {"__version__"}
    assert {name.split(".")[0] for name in shown} == exports

    package = _declarations_of(sorted((REPO_ROOT / "src/poli_page_fastapi").glob("*.py")))
    public = {
        name: signature
        for name, signature in package.items()
        if name.split(".")[0] in exports
        and (name.endswith(("__init__", "__call__")) or not name.split(".")[-1].startswith("_"))
    }
    del public["PdfStreamResponse.__call__"]  # the ASGI entry point, not called by users
    assert shown == public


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
