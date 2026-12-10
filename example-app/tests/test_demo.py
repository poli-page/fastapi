"""The demo routes take `project`, `template` and `name` (and the thumbnails `width` and
`format`) from the query, and hand them to the SDK.

The SDK is replaced by a recording fake (FastAPI's dependency override), so each test reads
the input the route built. The error handler is the app's own.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import main
import pytest
from fastapi.testclient import TestClient
from poli_page import PoliPageError, fs

from poli_page_fastapi import get_poli_page_client

PDF = b"%PDF-1.4\n%%EOF\n"
DEFAULT_INPUT = {"project": "getting-started", "template": "welcome", "data": {"name": "SDK Demo"}}


class FakeClient:
    """Records the input of every SDK call; a template that does not exist answers 404."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []
        self.render = SimpleNamespace(
            pdf=lambda payload: self._render("pdf", payload, PDF),
            pdf_stream=lambda payload: self._render("pdf_stream", payload, iter([PDF])),
            document=lambda payload: self._render(
                "document",
                payload,
                SimpleNamespace(
                    document_id="doc_abc123",
                    presigned_pdf_url="https://storage.example/doc_abc123.pdf",
                    expires_at="2026-09-29T10:00:22.000Z",
                    page_count=1,
                    size_bytes=len(PDF),
                ),
            ),
        )
        self.documents = SimpleNamespace(thumbnails=self._thumbnails)

    def _render(self, name: str, payload: dict[str, Any], result: Any) -> Any:
        self.calls.append((name, payload))
        if payload["template"] == "does-not-exist":
            raise PoliPageError(
                f"Template 'does-not-exist' not found in project '{payload['project']}'.",
                code="TEMPLATE_NOT_FOUND",
                status=404,
                request_id="req_demo_404",
            )
        return result

    def _thumbnails(self, document_id: str, options: dict[str, Any]) -> list[Any]:
        self.calls.append(("thumbnails", (document_id, options)))
        return [
            SimpleNamespace(
                page=1,
                width=options["width"],
                height=options["width"] * 2,
                content_type=f"image/{options['format']}",
                data="AAAA",
            )
        ]


@pytest.fixture
def fake() -> Iterator[FakeClient]:
    fake_client = FakeClient()
    main.app.dependency_overrides[get_poli_page_client] = lambda: fake_client
    yield fake_client
    main.app.dependency_overrides.clear()


@pytest.fixture
def http() -> TestClient:
    # No `with`: the lifespan (which builds the real client) does not run.
    return TestClient(main.app, raise_server_exceptions=False)


@pytest.fixture
def written(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[tuple[Any, Path]]:
    """Replaces `fs.render_to_file`: records the input, writes the PDF under `tmp_path`."""
    calls: list[tuple[Any, Path]] = []

    def render_to_file(client: Any, payload: Any, *, path: str) -> None:
        target = tmp_path / Path(path).name
        target.write_bytes(PDF)
        calls.append((payload, target))

    monkeypatch.setattr(fs, "render_to_file", render_to_file)
    monkeypatch.setattr(main, "OUTPUT_DIR", tmp_path)
    return calls


def _sent(fake: FakeClient, name: str) -> Any:
    [(_, payload)] = [call for call in fake.calls if call[0] == name]
    return payload


RENDER_ROUTES = [
    pytest.param("GET", "/render/pdf", "pdf", id="render-pdf"),
    pytest.param("GET", "/render/stream", "pdf_stream", id="render-stream"),
    pytest.param("POST", "/documents", "document", id="documents"),
]


@pytest.mark.parametrize(("method", "path", "call"), RENDER_ROUTES)
@pytest.mark.parametrize(
    ("query", "expected"),
    [
        pytest.param("", DEFAULT_INPUT, id="no-parameter"),
        pytest.param(
            "?name=Ada",
            {**DEFAULT_INPUT, "data": {"name": "Ada"}},
            id="name",
        ),
        pytest.param(
            "?project=my-project&template=invoice&name=Grace",
            {"project": "my-project", "template": "invoice", "data": {"name": "Grace"}},
            id="project-template-name",
        ),
    ],
)
def test_render_routes_build_the_sdk_input_from_the_query(
    fake: FakeClient,
    http: TestClient,
    method: str,
    path: str,
    call: str,
    query: str,
    expected: dict[str, Any],
) -> None:
    response = http.request(method, path + query)

    assert response.status_code == 200
    assert _sent(fake, call) == expected


@pytest.mark.parametrize(("method", "path", "call"), RENDER_ROUTES)
def test_render_routes_answer_the_404_payload_for_an_unknown_template(
    fake: FakeClient, http: TestClient, method: str, path: str, call: str
) -> None:
    response = http.request(method, path + "?template=does-not-exist")

    assert response.status_code == 404
    assert response.json() == {
        "code": "TEMPLATE_NOT_FOUND",
        "message": "Template 'does-not-exist' not found in project 'getting-started'.",
        "status": 404,
        "requestId": "req_demo_404",
    }
    assert _sent(fake, call)["template"] == "does-not-exist"


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        pytest.param("", DEFAULT_INPUT, id="no-parameter"),
        pytest.param(
            "?project=my-project&template=invoice&name=Ada",
            {"project": "my-project", "template": "invoice", "data": {"name": "Ada"}},
            id="query",
        ),
    ],
)
def test_render_file_builds_the_sdk_input_from_the_query(
    fake: FakeClient,
    written: list[tuple[Any, Path]],
    http: TestClient,
    query: str,
    expected: dict[str, Any],
) -> None:
    response = http.post("/render/file" + query)

    assert response.status_code == 200
    assert [payload for payload, _ in written] == [expected]
    assert response.json()["size_bytes"] == str(len(PDF))


@pytest.mark.parametrize(
    ("query", "options"),
    [
        pytest.param("", {"width": 320, "format": "png"}, id="no-parameter"),
        pytest.param("?width=64&format=jpeg", {"width": 64, "format": "jpeg"}, id="lower-bound"),
        pytest.param(
            "?width=1200&format=webp", {"width": 1200, "format": "webp"}, id="upper-bound"
        ),
        pytest.param("?width=500", {"width": 500, "format": "png"}, id="width-only"),
    ],
)
def test_thumbnails_pass_width_and_format_to_the_sdk(
    fake: FakeClient, http: TestClient, query: str, options: dict[str, Any]
) -> None:
    response = http.get("/documents/doc_abc123/thumbnails" + query)

    assert response.status_code == 200
    assert _sent(fake, "thumbnails") == ("doc_abc123", options)
    [thumbnail] = response.json()["thumbnails"]
    assert thumbnail["width"] == options["width"]
    assert thumbnail["content_type"] == f"image/{options['format']}"


@pytest.mark.parametrize(
    "query",
    [
        pytest.param("?width=63", id="width-below-range"),
        pytest.param("?width=1201", id="width-above-range"),
        pytest.param("?width=wide", id="width-not-a-number"),
        pytest.param("?width=" + "9" * 5000, id="width-too-long"),
        pytest.param("?width=\u0663\u0662\u0660", id="width-non-ascii-digits"),
        pytest.param("?format=gif", id="format-unknown"),
    ],
)
def test_thumbnails_answer_400_json_for_an_invalid_parameter(
    fake: FakeClient, http: TestClient, query: str
) -> None:
    response = http.get("/documents/doc_abc123/thumbnails" + query)

    assert response.status_code == 400
    assert response.headers["content-type"] == "application/json"
    assert response.json()["detail"].startswith(query.removeprefix("?").split("=")[0])
    assert fake.calls == []
