"""The demo: the routes take `project`, `template` and `name` (and the thumbnails `shortSide`,
`width` and `format`) from the query, and hand them to the SDK; the page is the vendored
`poli-demo/` kit and `demo-manifest.json` describes the routes to it.

The SDK is replaced by a recording fake (FastAPI's dependency override), so each test reads
the input the route built. The error handler is the app's own.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import tomllib
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import main
import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from poli_page import (
    DocumentDescriptor,
    DocumentProof,
    DocumentProofDocument,
    DocumentProofHashes,
    DocumentProofResult,
    Identity,
    IdentityAuth,
    IdentityKey,
    IdentityOrg,
    IntegrityMatch,
    PoliPageError,
    Thumbnail,
    VerifyResult,
    fs,
)

from poli_page_fastapi import get_poli_page_client

STATIC = Path(main.__file__).resolve().parent / "static"
MANIFEST = json.loads((STATIC / "demo-manifest.json").read_text())
STAMP = json.loads((STATIC / "poli-demo" / "STAMP.json").read_text())
PDF = b"%PDF-1.4\n%%EOF\n"
PREVIEW = SimpleNamespace(html="<html><body>preview</body></html>", page_count=1)
STORED_DOCUMENT = SimpleNamespace(sha256="ab" * 32)
DESCRIPTOR = DocumentDescriptor(
    document_id="doc_abc123",
    organization_id="org_1",
    project_id="prj_1",
    project_slug="getting-started",
    template_id="tpl_1",
    template_slug="welcome",
    environment="sandbox",
    api_key_id=None,
    format="A4",
    orientation="portrait",
    locale=None,
    page_count=1,
    size_bytes=len(PDF),
    created_at="2026-09-29T09:45:22.000Z",
    # The caller's own keys: the route must not rename them.
    metadata={"customer_id": "cust_123"},
    presigned_pdf_url="https://storage.example/doc_abc123.pdf",
    expires_at="2026-09-29T10:00:22.000Z",
)
PROOF = DocumentProofResult(
    proof=DocumentProof(
        iss="poli.page",
        iat=1,
        type="document-proof",
        version=1,
        document=DocumentProofDocument(
            id="doc_abc123",
            organization_id="org_1",
            project_id=None,
            project_slug="billing",
            template_slug="invoice",
            environment="sandbox",
            format="A4",
            page_count=1,
            size_bytes=15,
            state="available",
            created_at="2026-09-29T09:45:22.000Z",
        ),
        hashes=DocumentProofHashes(bundle_hash=None, data_sha256="cd" * 32, pdf_sha256="ab" * 32),
        engine_version="0.18.0",
    ),
    jws="a.b.c",
)
VERIFY = VerifyResult(
    matches=[
        IntegrityMatch(
            document_id="doc_abc123",
            project_slug="billing",
            template_slug="invoice",
            environment="sandbox",
            created_at="2026-09-29T09:45:22.000Z",
            state="available",
        )
    ]
)
IDENTITY = Identity(
    auth=IdentityAuth(
        environment="sandbox",
        expires_at=None,
        key_type="standard",
        mode="api-key",
        projects=None,
        role=None,
        service_account=None,
    ),
    key=IdentityKey(
        id="key_1",
        name="Billing service",
        prefix="pp_sandbox_",
        preview="pp_sandbox_3f9a...d7e8",
        created_at="2026-09-29T10:00:00.000Z",
        last_used_at=None,
    ),
    org=IdentityOrg(id="org_1", name="Acme", slug="acme", tier="pro", lifecycle_status="active"),
)
DEFAULT_INPUT = {"project": "getting-started", "template": "welcome", "data": {"name": "SDK Demo"}}


class FakeClient:
    """Records the input of every SDK call; a template that does not exist answers 404."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []
        self.render = SimpleNamespace(
            pdf=lambda payload: self._render("pdf", payload, PDF),
            pdf_stream=lambda payload: self._render("pdf_stream", payload, iter([PDF])),
            preview=lambda payload: self._render("preview", payload, PREVIEW),
            document=lambda payload: self._render("document", payload, DESCRIPTOR),
        )
        self.documents = SimpleNamespace(
            thumbnails=self._thumbnails,
            get=lambda document_id: self._record("get", document_id, STORED_DOCUMENT),
            proof=lambda document_id: self._record("proof", document_id, PROOF),
            verify=lambda sha256: self._record("verify", sha256, VERIFY),
        )
        self.auth = SimpleNamespace(whoami=lambda: self._record("whoami", None, IDENTITY))

    def _record(self, name: str, argument: Any, result: Any) -> Any:
        self.calls.append((name, argument))
        return result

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
        return [Thumbnail(page=1, width=400, height=800, content_type="image/jpeg", data="AAAA")]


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
    pytest.param("GET", "/render/preview", "preview", id="render-preview"),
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
        pytest.param("", {}, id="no-parameter"),
        pytest.param("?width=-5&format=jpeg", {"width": -5, "format": "jpeg"}, id="below-bounds"),
        pytest.param(
            "?width=9999&format=webp", {"width": 9999, "format": "webp"}, id="above-bounds"
        ),
        pytest.param("?width=500", {"width": 500}, id="width-only"),
        pytest.param("?shortSide=500", {"short_side": 500}, id="short-side-only"),
        # The API refuses the two together, so both reach it.
        pytest.param(
            "?shortSide=500&width=200", {"short_side": 500, "width": 200}, id="both-sides"
        ),
        pytest.param("?format=png", {"format": "png"}, id="format-only"),
    ],
)
def test_thumbnails_pass_the_options_to_the_sdk(
    fake: FakeClient, http: TestClient, query: str, options: dict[str, Any]
) -> None:
    response = http.get("/documents/doc_abc123/thumbnails" + query)

    assert response.status_code == 200
    assert _sent(fake, "thumbnails") == ("doc_abc123", options)
    [thumbnail] = response.json()
    assert thumbnail["contentType"] == "image/jpeg"


NOT_AN_INTEGER = "width must be an integer"


@pytest.mark.parametrize(
    ("query", "message"),
    [
        pytest.param("?width=wide", NOT_AN_INTEGER, id="width-not-a-number"),
        pytest.param("?width=", NOT_AN_INTEGER, id="width-empty"),
        pytest.param("?width=" + "9" * 5000, NOT_AN_INTEGER, id="width-too-long"),
        pytest.param("?width=\u0663\u0662\u0660", NOT_AN_INTEGER, id="width-non-ascii-digits"),
        pytest.param("?shortSide=wide", "shortSide must be an integer", id="short-side"),
        pytest.param("?format=gif", "format must be one of png, jpeg, webp.", id="format-unknown"),
    ],
)
def test_thumbnails_answer_400_json_for_an_invalid_parameter(
    fake: FakeClient, http: TestClient, query: str, message: str
) -> None:
    response = http.get("/documents/doc_abc123/thumbnails" + query)

    assert response.status_code == 400
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {
        "code": "VALIDATION_ERROR",
        "message": message,
        "status": 400,
        "requestId": None,
    }
    assert fake.calls == []


def test_render_preview_answers_the_html(fake: FakeClient, http: TestClient) -> None:
    response = http.get("/render/preview")

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/html; charset=utf-8"
    assert response.text == PREVIEW.html


def test_the_proof_route_answers_the_proof_and_its_jws(fake: FakeClient, http: TestClient) -> None:
    response = http.get("/documents/doc_abc123/proof")

    assert response.status_code == 200
    assert fake.calls == [("proof", "doc_abc123")]
    body = response.json()
    assert body["jws"] == "a.b.c"
    assert body["proof"]["document"]["id"] == "doc_abc123"
    assert body["proof"]["hashes"]["pdfSha256"] == "ab" * 32


def test_the_verify_route_looks_up_the_hash_of_the_stored_pdf(
    fake: FakeClient, http: TestClient
) -> None:
    response = http.get("/documents/doc_abc123/verify")

    assert response.status_code == 200
    assert fake.calls == [("get", "doc_abc123"), ("verify", "ab" * 32)]
    [match] = response.json()["matches"]
    assert match["documentId"] == "doc_abc123"
    assert match["state"] == "available"


def test_the_verify_route_answers_409_for_a_document_without_a_hash(
    fake: FakeClient, http: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(STORED_DOCUMENT, "sha256", None)

    response = http.get("/documents/doc_abc123/verify")

    assert response.status_code == 409
    assert response.json() == {"detail": "The API did not send a SHA-256 for this document."}
    assert fake.calls == [("get", "doc_abc123")]


def test_the_me_route_answers_the_identity_of_the_key(fake: FakeClient, http: TestClient) -> None:
    response = http.get("/me")

    assert response.status_code == 200
    assert fake.calls == [("whoami", None)]
    assert response.json()["org"]["slug"] == "acme"
    assert response.json()["key"]["preview"] == "pp_sandbox_3f9a...d7e8"


def _normalized(text: str) -> str:
    return " ".join(text.split())


def _handler(method: str, path: str) -> Any:
    [route] = [
        route
        for route in main.app.routes
        if isinstance(route, APIRoute) and route.path == path and method in (route.methods or set())
    ]
    return route.endpoint


def test_the_home_page_is_the_demo_kit_page(http: TestClient) -> None:
    response = http.get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert response.content == (STATIC / "poli-demo" / "index.html").read_bytes()


@pytest.mark.parametrize("name", ["demo.js", "demo.css", "fonts/ibm-plex-sans-latin.woff2"])
def test_the_kit_files_are_served_under_poli_demo(http: TestClient, name: str) -> None:
    response = http.get(f"/poli-demo/{name}")

    assert response.status_code == 200
    assert response.content == (STATIC / "poli-demo" / name).read_bytes()


def test_the_manifest_is_served(http: TestClient) -> None:
    response = http.get("/demo-manifest.json")

    assert response.status_code == 200
    assert response.json() == MANIFEST


def test_the_manifest_lists_every_demo_route() -> None:
    declared = {
        (call["method"], call["route"].replace("{id}", "{document_id}"))
        for call in MANIFEST["calls"]
    }
    served = {
        (method, route.path)
        for route in main.app.routes
        if isinstance(route, APIRoute) and route.include_in_schema
        for method in route.methods or ()
    }

    assert declared == served


@pytest.mark.parametrize("call", MANIFEST["calls"], ids=lambda call: call["id"])
def test_the_manifest_code_is_the_handler_source(call: dict[str, Any]) -> None:
    route = call["route"].replace("{id}", "{document_id}")
    source = inspect.getsource(_handler(call["method"], route))

    assert _normalized(call["code"]) in _normalized(source)


def test_the_manifest_version_is_the_pinned_package_version() -> None:
    lock = tomllib.loads((Path(main.__file__).resolve().parent / "uv.lock").read_text())
    [pinned] = [package for package in lock["package"] if package["name"] == MANIFEST["package"]]

    assert MANIFEST["version"] == pinned["version"]


@pytest.mark.parametrize("name", sorted(STAMP["files"]))
def test_the_kit_files_match_their_stamp(name: str) -> None:
    digest = hashlib.sha256((STATIC / "poli-demo" / name).read_bytes()).hexdigest()

    assert digest == STAMP["files"][name]


def test_the_stored_document_answers_the_id_the_kit_reads(
    fake: FakeClient, http: TestClient
) -> None:
    response = http.post("/documents")

    body = response.json()
    assert body["id"] == "doc_abc123"
    assert body["documentId"] == "doc_abc123"
    assert body["presignedPdfUrl"] == DESCRIPTOR.presigned_pdf_url
    assert body["metadata"] == {"customer_id": "cust_123"}
    # The SDK's private fields (`_client`) stay out of the answer.
    assert "Client" not in body
