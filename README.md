# poli-page-fastapi

[![Pypi](https://img.shields.io/pypi/v/poli-page-fastapi?style=flat&logo=python&logoColor=ffffff&label=Pypi&cacheSeconds=3600)](https://pypi.org/project/poli-page-fastapi/)
[![Downloads](https://img.shields.io/pypi/dm/poli-page-fastapi?style=flat&logo=python&logoColor=ffffff&label=Downloads&cacheSeconds=3600)](https://pypi.org/project/poli-page-fastapi/)
[![Ci](https://img.shields.io/github/actions/workflow/status/poli-page/fastapi/ci.yml?branch=main&style=flat&logo=githubactions&logoColor=ffffff&label=Ci)](https://github.com/poli-page/fastapi/actions/workflows/ci.yml)
[![Codeql](https://img.shields.io/github/actions/workflow/status/poli-page/fastapi/codeql.yml?branch=main&style=flat&logo=github&logoColor=ffffff&label=Codeql)](https://github.com/poli-page/fastapi/actions/workflows/codeql.yml)
[![Coverage](https://img.shields.io/codecov/c/github/poli-page/fastapi?style=flat&logo=codecov&logoColor=ffffff&label=Coverage)](https://codecov.io/gh/poli-page/fastapi)
[![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.12%20%7C%203.13-blue?style=flat&logo=python&logoColor=ffffff)](https://github.com/poli-page/fastapi)
[![Fastapi](https://img.shields.io/badge/Fastapi-0.100%20%7C%200.110-blue?style=flat&logo=fastapi&logoColor=ffffff)](https://fastapi.tiangolo.com/)
[![Types](https://img.shields.io/badge/Types-py.typed-blue?style=flat&logo=python&logoColor=ffffff)](https://peps.python.org/pep-0561/)
[![Linter](https://img.shields.io/badge/Linter-Ruff-blue?style=flat&logo=python&logoColor=ffffff)](https://github.com/astral-sh/ruff)
[![Deps](https://img.shields.io/badge/Deps-up%20to%20date-brightgreen?style=flat&logo=python&logoColor=ffffff)](https://github.com/poli-page/fastapi/network/dependencies)
[![Docs](https://img.shields.io/badge/Docs-online-brightgreen?style=flat&logo=readthedocs&logoColor=ffffff)](https://poli-page.github.io/fastapi/getting-started/install/)
[![License](https://img.shields.io/github/license/poli-page/fastapi?style=flat&logo=gnu&logoColor=ffffff&label=License)](LICENSE)

> Render Poli Page documents from FastAPI endpoints.

→ **Documentation**: https://poli-page.github.io/fastapi/

## About

This package exposes the Poli Page Python SDK as a FastAPI dependency: a memoised client factory you inject with `Depends()`, Starlette response subclasses that ship the correct PDF headers, and a pydantic-settings reader for `POLI_PAGE_*` env vars. It is a thin wrapper around [`poli-page`](https://pypi.org/project/poli-page/) — the SDK owns transport, retries, error classification, and stream chunking.

**When to use this:**

- You return generated PDFs from FastAPI routes and want `Depends()` instead of a hand-rolled global client.
- You want correct `Content-Type`, RFC 5987 `Content-Disposition`, and `Cache-Control` headers without writing them yourself.
- You want exceptions raised by the SDK to surface as typed JSON responses.

**When not to:**

- You are not on FastAPI — use [`poli-page`](https://pypi.org/project/poli-page/) directly, or the integration for your framework.
- You need a CLI command, an `APIRoute` subclass, or an automatic OpenAPI extension — this package ships none of those by design.

## Requirements

- Python 3.11, 3.12, or 3.13
- FastAPI `>=0.100,<1.0`
- Pydantic v2 and pydantic-settings v2
- The `poli-page` Python SDK 0.33.x (installed with the package, `poli-page>=0.33,<0.34`)

## Install

```bash
pip install poli-page-fastapi
```

This installs the `poli-page` SDK 0.33.x with it.

Set the API key in your environment before the app starts:

```bash
# .env (or your shell)
POLI_PAGE_API_KEY=pp_sandbox_...
```

Get a key at [app.poli.page/settings/api-keys](https://app.poli.page/settings/api-keys). The package does not call `load_dotenv()` for you — load the file yourself, or rely on pydantic-settings' `SettingsConfigDict(env_file=...)`.

## API keys

A key is `pp_{environment}_{32 lowercase hex}` and belongs to one environment of your organization. The key alone selects the environment, and so which published copy of a project renders: render inputs carry no version.

| Environment                           | Key            | Watermark | Counted |
| ------------------------------------- | -------------- | --------- | ------- |
| `sandbox` (every org)                 | `pp_sandbox_…` | yes       | no      |
| `live` (every org, deletable on Pro+) | `pp_live_…`    | no        | yes     |
| created on Pro+ (e.g. `staging`)      | `pp_staging_…` | no        | yes     |

"Counted" means the render counts toward the organization's monthly PDF quota.

The API is the only authority on keys. This package checks only that `POLI_PAGE_API_KEY` is set and not empty. A value that does not match `pp_{environment}_{32 lowercase hex}` logs one warning through the `poli_page_fastapi.settings` logger, which names the expected format and shows no part of the key, and the client starts anyway: the API answers `401 INVALID_API_KEY` (or `401 MISSING_API_KEY` for a value without `pp_`) if the key is not valid. A key passed explicitly (`PoliPageSettings(api_key=…)`) gets the same check. When that explicit value is `None` or empty, the client is built without a key and the SDK reads `POLI_PAGE_API_KEY` itself, so that value is checked instead.

## Quick start

[`example-app/snippets/quick_start.py`](https://github.com/poli-page/fastapi/blob/main/example-app/snippets/quick_start.py) is a complete app: it sets up `setup_poli_page`, injects the client with `Depends(get_poli_page_client)` and answers one invoice as a `PdfResponse`.

Save it as `main.py`, run `uvicorn main:app`, and `GET /invoice/INV-001.pdf` returns a PDF with the correct headers. The project and template must be published to your key's environment; with a fresh `sandbox` key, use project `getting-started`, template `welcome` and data `{"name": "World"}`. `setup_poli_page(app)` builds the client at startup, closes it at shutdown (your own `lifespan` still runs, inside it), and registers the error handler (see [Errors](#errors)).

## Configuration

`PoliPageSettings` reads `POLI_PAGE_*` env vars and maps one-to-one with the SDK's `PoliPage(__init__)` kwargs. Unset fields fall through to the SDK's defaults.

| Env var                  | Field         | Type    | Notes                                       |
| ------------------------ | ------------- | ------- | ------------------------------------------- |
| `POLI_PAGE_API_KEY`      | `api_key`     | `str`   | Required: missing or empty, building the client raises `PoliPageError`. A value that is not `pp_{environment}_{32 lowercase hex}` logs one warning, then the API decides (see [API keys](#api-keys)). |
| `POLI_PAGE_BASE_URL`     | `base_url`    | `str`   | Override for sandbox or regional endpoints. |
| `POLI_PAGE_TIMEOUT`      | `timeout`     | `float` | Per-request timeout in seconds, `(0, 600]`. It also bounds the PDF download: a download that outlasts it raises `DOWNLOAD_FAILED` (answered `500`), not `timeout`. |
| `POLI_PAGE_MAX_RETRIES`  | `max_retries` | `int`   | Retries per failed request, `[0, 10]`.      |
| `POLI_PAGE_RETRY_DELAY`  | `retry_delay` | `float` | Initial backoff in seconds, `[0, 30]`.      |

To use explicit settings on a per-router or per-endpoint basis, pass a `PoliPageSettings` instance to `PoliPageDependency`. [`example-app/snippets/configuration.py`](https://github.com/poli-page/fastapi/blob/main/example-app/snippets/configuration.py) builds one with its own `timeout` and injects it into a route.

## API at a glance

| Symbol                      | Purpose                                                                |
| --------------------------- | ---------------------------------------------------------------------- |
| `get_poli_page_client`      | `@lru_cache` memoised factory — the canonical `Depends(...)` target.   |
| `PoliPageDependency`        | Class-based dependency for per-router or per-instance settings.        |
| `PoliPageSettings`          | Pydantic-settings reader for `POLI_PAGE_*` env vars.                   |
| `PdfResponse`               | `Response` subclass for `client.render.pdf` bytes.                     |
| `PdfStreamResponse`         | `StreamingResponse` subclass for `client.render.pdf_stream(...)`: pass the SDK stream as is, so SDK errors reach the error handler. |
| `PreviewResponse`           | `text/html` response for the stored HTML from `client.documents.preview`. |
| `DocumentRedirectResponse`  | 302/308 redirect to a presigned document URL.                          |
| `setup_poli_page`           | Sets up an app: the client lifespan and the error handler (on by default). |
| `poli_page_exception_handler` | The error handler: answers a `PoliPageError` with its `to_payload()` JSON. |
| `poli_page_lifespan`        | ASGI lifespan that warms the client on startup and closes on shutdown. |

Full reference: the exports of [`src/poli_page_fastapi/__init__.py`](https://github.com/poli-page/fastapi/blob/main/src/poli_page_fastapi/__init__.py) and their docstrings, and the [SDK reference](https://docs.poli.page/reference/sdk/).

## Errors

### Error handler (on by default)

`setup_poli_page(app)` registers `poli_page_exception_handler` for `PoliPageError`. A route that lets an SDK error through answers JSON:

- the body is the SDK's `exc.to_payload()`, exactly `{"code", "message", "status", "requestId"}`;
- the HTTP status is that payload's `status`: the API's status for an API error, `503` for `network_error`, `504` for `timeout`, `502` for `invalid_response` (a `2xx` whose body is not JSON, usually from a proxy between the SDK and the API), and `500` when the error has none, such as `io_error` (`render_to_file` could not write the file) or a `DOWNLOAD_FAILED` without a storage status (the body's `status` is then `null`);
- `Content-Type: application/json`, with `Cache-Control: no-store, private`.

```json
{
  "code": "TEMPLATE_NOT_FOUND",
  "message": "Template 'does-not-exist' not found in project 'getting-started'.",
  "status": 404,
  "requestId": "req_..."
}
```

Other exceptions are not touched. To handle SDK errors yourself, turn the handler off with `setup_poli_page(app, error_handler=False)`, as [`example-app/snippets/error_handler_off.py`](https://github.com/poli-page/fastapi/blob/main/example-app/snippets/error_handler_off.py) does.

`FastAPI(lifespan=poli_page_lifespan)` on its own registers no handler: use `setup_poli_page(app)` instead (not both, or the client lifespan runs twice), or register the handler yourself with `app.add_exception_handler(PoliPageError, poli_page_exception_handler)`. Call `setup_poli_page` before the app starts; afterwards it raises `RuntimeError`.

For a streamed PDF, pass the SDK stream to `PdfStreamResponse` as is, `PdfStreamResponse(client.render.pdf_stream(input))`, instead of opening it inside a generator: an error raised once the body is streaming comes after the `200` is sent, and no handler can answer it. The response closes the stream when it ends, including when the client disconnects, and before it runs a `background` task. Opening the stream sends the render and the download's first request synchronously, so build the response in a `def` route (FastAPI runs it in its threadpool), or through `run_in_threadpool` in an `async def` route.

### Error types

The SDK raises one exception family rooted at `PoliPageError`. The four categories in the shared taxonomy map to these SDK classes:

- **Auth** — `AuthenticationError`
- **Rate limit** — `RateLimitError`
- **Request rejected** — `BadRequestError`, `UnprocessableEntityError` (4xx subclasses of `APIStatusError`)
- **Network / transport** — `APIConnectionError`, `APITimeoutError`

Two more codes come from the SDK itself: `invalid_response` (`InvalidResponseError`, a `2xx` whose body is not JSON) and `io_error` (a `PoliPageError` from `render_to_file` when it cannot write the file, with the `OSError` as `__cause__`).

Catch one in the route when it needs its own answer, as [`example-app/snippets/rate_limit.py`](https://github.com/poli-page/fastapi/blob/main/example-app/snippets/rate_limit.py) does for `RateLimitError`.

## Example app

[`example-app/`](https://github.com/poli-page/fastapi/tree/main/example-app) is a self-contained FastAPI app with the shared Poli Page demo explorer at `GET /` (pick a call, edit its fields, run it, see the handler's own code and the result). It exercises every SDK method — `render.pdf`, `render.pdf_stream`, `render.preview`, `render.document`, document retrieval, `documents.preview`, `documents.proof`, `documents.verify`, `auth.whoami`, thumbnails, and deletion — and demonstrates `setup_poli_page()`, `Depends()`, the response helpers and the default error handler (`GET /errors/not-found` answers `404 TEMPLATE_NOT_FOUND`). Set `POLI_PAGE_API_KEY` to a sandbox key (`pp_sandbox_…`); `POLI_PAGE_BASE_URL` is optional.

```bash
cd example-app
uv sync
uv run uvicorn main:app --reload --port 8000
```

Open <http://localhost:8000>.

Its routes:

| Method | Path | SDK feature |
| --- | --- | --- |
| `GET` | `/render/pdf` | `render.pdf` |
| `GET` | `/render/stream` | `render.pdf_stream` |
| `GET` | `/render/preview` | `render.preview` |
| `POST` | `/render/file` | `poli_page.fs.render_to_file` |
| `POST` | `/documents` | `render.document` |
| `GET` | `/documents/{id}` | `documents.get` |
| `GET` | `/documents/{id}/preview` | `documents.preview` |
| `GET` | `/documents/{id}/thumbnails` | `documents.thumbnails` |
| `GET` | `/documents/{id}/proof` | `documents.proof` |
| `GET` | `/documents/{id}/verify` | `documents.get`, then `documents.verify` |
| `DELETE` | `/documents/{id}` | `documents.delete` |
| `GET` | `/me` | `auth.whoami` |
| `GET` | `/errors/not-found` | `render.pdf` on a missing template: the error handler answers `404` |

## Going further

- Wiring `poli_page_lifespan` by hand instead of `setup_poli_page`: [Client access](https://poli-page.github.io/fastapi/concepts/client-access/).
- Calling the sync client from `async def` routes via `run_in_threadpool`: [Client access](https://poli-page.github.io/fastapi/concepts/client-access/).
- Overriding `get_poli_page_client` with `app.dependency_overrides`, and the `TestClient` context-manager requirement: [Testing](https://poli-page.github.io/fastapi/production/testing/).
- The full status mapping the global exception handler applies: [Errors](https://poli-page.github.io/fastapi/production/errors/).
- RFC 8187 filename encoding, `inline=True`, and streaming responses: [Responses](https://poli-page.github.io/fastapi/concepts/responses/).

## Compatibility

| Package version | `poli-page` SDK | FastAPI                | Python              |
| --------------- | --------------- | ---------------------- | ------------------- |
| 0.33.x          | 0.33.x          | `^0.100`, `^0.110`     | 3.11, 3.12, 3.13    |
| 0.17.x          | 0.17.x          | `^0.100`, `^0.110`     | 3.11, 3.12, 3.13    |
| 0.15.x          | 0.15.x          | `^0.100`, `^0.110`     | 3.11, 3.12, 3.13    |
| 0.13.x          | 0.13.x          | `^0.100`, `^0.110`     | 3.11, 3.12, 3.13    |

Tested against the FastAPI versions listed above; other 0.x releases in that range are expected to work. The package shares its major.minor with the Poli Page API and requires the SDK of the same minor: `poli-page>=0.33,<0.34`.

## Contributing

Run the checks CI runs from the repository root: `uv sync --all-extras`, then `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src tests example-app/tests` and `uv run pytest tests/unit`.

### Contract tests

`example-app/tests/test_contract.py` runs the integration cases (`kind: "impl"`) of the [Poli Page API contract](https://github.com/poli-page/api-contract) against the example app: a local server plays the API, the app's SDK points at it through `POLI_PAGE_BASE_URL`, and FastAPI's `TestClient` checks each answer. CI runs them against the contract version pinned in `api-contract.pin`. Locally:

```bash
cd example-app
uv sync
POLI_CONTRACT=<path to contract.json> uv run pytest
```

Every `impl` case must pass, and the test fails without `POLI_CONTRACT`. The same test file checks the example app's demo manifest against the contract's demo routes, and its `static/poli-demo/` against the contract's `demo-kit/`, with the contract repo's `check-consumer.py`, which it downloads with `curl` at the pinned commit. Its `docs` command checks there too that this README and the docs site name every demo route, and that a moved `api-contract.pin` has a `CHANGELOG.md` entry. In a shallow clone, such as CI's, the test clones the repository to read the release tags. Both need network access.

## License

Released under the MIT License — see [LICENSE](https://github.com/poli-page/fastapi/blob/main/LICENSE).
