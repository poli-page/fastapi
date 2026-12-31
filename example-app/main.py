"""Interactive demo app for poli-page-fastapi.

Follows the Poli Page demo contract step for step. The home page (GET /)
serves the shared Poli Page demo explorer (static/poli-demo/), which reads
/demo-manifest.json (static/demo-manifest.json) and runs the routes below.

Run:
    uv run uvicorn main:app --reload --port 8000
"""

from __future__ import annotations

import dataclasses
import logging
import re
from pathlib import Path
from typing import Annotated, Any, Literal, cast

from dotenv import load_dotenv

# example-app/.env, if present; real shell exports win.
_ENV_FILE = Path(__file__).resolve().parent / ".env"
if _ENV_FILE.exists():
    load_dotenv(_ENV_FILE, override=False)

from fastapi import Depends, FastAPI, HTTPException, Query  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse, Response  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from poli_page import (  # noqa: E402
    PoliPage,
    PoliPageError,
    RenderInput,
    ThumbnailOptions,
    fs,
)

from poli_page_fastapi import (  # noqa: E402
    DocumentRedirectResponse,
    PdfResponse,
    PdfStreamResponse,
    PreviewResponse,
    get_poli_page_client,
    setup_poli_page,
)

logger = logging.getLogger("example-app")
logging.basicConfig(level=logging.INFO)

DEMO_PROJECT = "getting-started"
DEMO_TEMPLATE = "welcome"
DEMO_NAME = "SDK Demo"
OUTPUT_DIR = Path(__file__).resolve().parent / "output"
STATIC_DIR = Path(__file__).resolve().parent / "static"
DEMO_PAGE = STATIC_DIR / "poli-demo" / "index.html"

THUMBNAIL_FORMATS = ("png", "jpeg", "webp")

Client = Annotated[PoliPage, Depends(get_poli_page_client)]


def wire(result: Any) -> dict[str, Any]:
    """An SDK result under the API's wire names: its snake_case dataclass fields in camelCase."""
    return {
        first + "".join(word.capitalize() for word in rest): _wire_value(
            getattr(result, field.name)
        )
        for field in dataclasses.fields(result)
        # A leading underscore is the SDK's own (a descriptor's client).
        if not field.name.startswith("_")
        for first, *rest in [field.name.split("_")]
    }


def _wire_value(value: Any) -> Any:
    # Dicts (your `metadata`) are answered as they are, keys included.
    if dataclasses.is_dataclass(value):
        return wire(value)
    if isinstance(value, list):
        return [_wire_value(item) for item in value]
    return value


def demo_input(
    project: str = DEMO_PROJECT, template: str = DEMO_TEMPLATE, name: str = DEMO_NAME
) -> RenderInput:
    """The SDK input of the render routes: `?project`, `?template` and `?name`, each optional."""
    return {"project": project, "template": template, "data": {"name": name}}


DemoInput = Annotated[RenderInput, Depends(demo_input)]

app = FastAPI(
    title="poli-page-fastapi demo",
    description="Interactive demo of every SDK feature",
)
# Builds the client at startup, closes it at shutdown, and answers an uncaught
# PoliPageError with its to_payload() JSON (the integration's error handler).
setup_poli_page(app)


@app.get("/", include_in_schema=False)
def demo_page() -> FileResponse:
    return FileResponse(DEMO_PAGE)


# ----- 1. render.pdf
@app.get("/render/pdf", response_class=PdfResponse, tags=["render"])
def render_pdf(client: Client, payload: DemoInput) -> PdfResponse:
    pdf = client.render.pdf(payload)
    return PdfResponse(pdf, filename="welcome.pdf", inline=True)


# ----- 2. render.pdf_stream
@app.get("/render/stream", response_class=PdfStreamResponse, tags=["render"])
def render_stream(client: Client, payload: DemoInput) -> PdfStreamResponse:
    # The SDK stream goes to PdfStreamResponse as is: the render and the download start
    # in the route, so an SDK error reaches the error handler instead of a started 200 PDF.
    stream = client.render.pdf_stream(payload)
    return PdfStreamResponse(stream, filename="welcome-stream.pdf", inline=True)


# ----- 2b. render.preview
@app.get("/render/preview", response_class=PreviewResponse, tags=["render"])
def render_preview(client: Client, payload: DemoInput) -> PreviewResponse:
    preview = client.render.preview(payload)
    return PreviewResponse(preview.html)


# ----- 3. render_to_file
@app.post("/render/file", tags=["render"])
def render_to_file(client: Client, payload: DemoInput) -> dict[str, str]:
    output = OUTPUT_DIR / "welcome.pdf"
    output.parent.mkdir(exist_ok=True)
    fs.render_to_file(client, payload, path=str(output))
    return {"path": str(output), "size_bytes": str(output.stat().st_size)}


# ----- 4. render.document
@app.post("/documents", tags=["documents"])
def document_create(client: Client, payload: DemoInput) -> dict[str, Any]:
    descriptor = client.render.document(payload)
    # `id` is the key the demo explorer reads.
    return {"id": descriptor.document_id, **wire(descriptor)}


# ----- 5. documents.get
@app.get("/documents/{document_id}", tags=["documents"])
def document_get(document_id: str, client: Client) -> DocumentRedirectResponse:
    descriptor = client.documents.get(document_id)
    return DocumentRedirectResponse(descriptor.presigned_pdf_url)


def invalid_parameter(message: str) -> PoliPageError:
    """A bad query value, which the error handler answers as the API's `VALIDATION_ERROR`."""
    return PoliPageError(message, code="VALIDATION_ERROR", status=400)


def integer_parameter(name: str, value: str) -> int:
    # The API owns the bounds. The length: `int` refuses a string of thousands of digits.
    if not re.fullmatch(r"-?[0-9]{1,18}", value):
        raise invalid_parameter(f"{name} must be an integer")
    return int(value)


def thumbnail_options(
    short_side: Annotated[str | None, Query(alias="shortSide")] = None,
    width: str | None = None,
    format: str | None = None,
) -> ThumbnailOptions:
    """`?shortSide`, `?width` and `?format`, each optional: the API's default applies to one not given.

    `width` is the deprecated name of `shortSide`; the API refuses both together.
    """
    options: ThumbnailOptions = {}
    if short_side is not None:
        options["short_side"] = integer_parameter("shortSide", short_side)
    if width is not None:
        options["width"] = integer_parameter("width", width)
    if format is not None:
        if format not in THUMBNAIL_FORMATS:
            raise invalid_parameter(f"format must be one of {', '.join(THUMBNAIL_FORMATS)}.")
        options["format"] = cast(Literal["png", "jpeg", "webp"], format)
    return options


# ----- 6. documents.thumbnails
@app.get("/documents/{document_id}/thumbnails", tags=["documents"])
def document_thumbnails(
    document_id: str,
    client: Client,
    options: Annotated[ThumbnailOptions, Depends(thumbnail_options)],
) -> list[dict[str, Any]]:
    return [wire(thumbnail) for thumbnail in client.documents.thumbnails(document_id, options)]


# ----- 7. documents.preview
@app.get("/documents/{document_id}/preview", response_class=PreviewResponse, tags=["documents"])
def document_preview(document_id: str, client: Client) -> PreviewResponse:
    preview = client.documents.preview(document_id)
    return PreviewResponse(preview.html)


# ----- 8. documents.delete
@app.delete("/documents/{document_id}", status_code=204, tags=["documents"])
def document_delete(document_id: str, client: Client) -> Response:
    client.documents.delete(document_id)
    return Response(status_code=204)


# ----- 8b. documents.proof
@app.get("/documents/{document_id}/proof", tags=["documents"])
def document_proof(document_id: str, client: Client) -> dict[str, Any]:
    return wire(client.documents.proof(document_id))


# ----- 8c. documents.verify — is the stored PDF's SHA-256 one the API issued?
@app.get("/documents/{document_id}/verify", tags=["documents"])
def document_verify(document_id: str, client: Client) -> dict[str, Any]:
    descriptor = client.documents.get(document_id)
    if descriptor.sha256 is None:
        raise HTTPException(409, "The API did not send a SHA-256 for this document.")
    return wire(client.documents.verify(descriptor.sha256))


# ----- 8d. auth.whoami
@app.get("/me", tags=["auth"])
def whoami(client: Client) -> dict[str, Any]:
    return wire(client.auth.whoami())


# ----- 9. Error handling — a template that does not exist answers 404 TEMPLATE_NOT_FOUND
@app.get("/errors/not-found", tags=["errors"])
def error_not_found(client: Client) -> JSONResponse:
    client.render.pdf(
        {
            "project": DEMO_PROJECT,
            "template": "does-not-exist",
            "data": {},
        }
    )
    raise HTTPException(status_code=500, detail="Expected SDK to raise; did not.")


# The demo explorer's files: /poli-demo/* (the vendored kit) and /demo-manifest.json.
# Mounted last: the routes above answer first.
app.mount("/", StaticFiles(directory=STATIC_DIR), name="static")
