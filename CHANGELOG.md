# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed
- Passes the Poli Page API contract at `api-contract.pin` (`cda6454` v0.33.0-dev.3, it was `8388328` v0.22.0): the one of the sdk-python main commit `2d7b364` (recorded in `sdk.pin`), which the package and the example app install from git (`[tool.uv.sources]`, `uv.lock`) until the SDK releases it. The package's own code needs no change: the error handler answers the API's new `UNSUPPORTED_FEATURE` (422) as it does any other code. A diagnostic's `kind` may now also be `ignored-attribute` or `ignored-style`; the example app returns it as the API sent it.
- Example app: new routes for the SDK calls the contract now covers: `GET /render/preview` (`render.preview`), `GET /documents/{id}/proof` (`documents.proof`), `GET /documents/{id}/verify` (`documents.verify`, on the hash of the stored PDF) and `GET /me` (`auth.whoami`), listed in the explorer's manifest. Its contract test now compares a request body where the contract's expectation has one.
- Requires the `poli-page` SDK 0.33 (`poli-page>=0.33,<0.34`, it was `>=0.17,<0.18`), in the package and in the example app. `main` cannot be released while it installs that SDK from git (the rules in `RELEASING.md`).
- Example app: the dashboard page at `/` is replaced by the shared Poli Page demo explorer (`static/poli-demo/`), with a manifest at `/demo-manifest.json` whose code samples are the handlers' own source, checked by a test. `POST /documents` also answers `id` (the same value as `documentId`), which the explorer reads.
- Example app: the render routes take `project`, `template` and `name` from the query, and the thumbnails route takes `shortSide` (the short side of each page in pixels, an integer whose bounds the API checks; it replaces `width`, which is now ignored) and `format` (`png`, `jpeg`, `webp`), all optional: only those given are sent to the API, whose defaults apply to the others (they were 320 and `png`). A bad value answers a `400` with `{code: "VALIDATION_ERROR", message, status, requestId}`. Without parameters the default input is `getting-started` / `welcome` with `name` `SDK Demo` (it was `FastAPI demo`).
- Example app: the routes that answer an SDK result use the API's field names in camelCase (`documentId`, it was `document_id`; `metadata` keys are unchanged). `POST /documents` answers the whole document descriptor, and the thumbnails route answers a bare array (it was `{"thumbnails": [...]}`).
- Example app contract test: every `impl` case must pass, a missing `POLI_CONTRACT` fails outside CI too, and `tests/contract-skip.json` is gone.
- Example app contract test: it fails on a demo manifest whose calls differ from the contract's demo routes (`implDemo`, plus `render_to_file` and the error one) in a call, a route, a group or its fields, and on a `static/poli-demo/` that is not the `demo-kit/` of the pinned contract, with the contract repo's `check-consumer.py`.
- Example app contract test: it also runs `check-consumer.py docs`, which fails on a demo route that the README or the docs site does not name. Both now list the example app's routes.
- Docs: the Install, Quick start, Client access, Configuration and Responses pages embed their code from `example-app/snippets/`, which the example app's tests run, and the README links to those files in place of its Python blocks.
- Docs: the Errors, Observability, Testing and API pages embed their code from `example-app/snippets/` too. The Errors example is now the `RateLimitError` app that the README links to (its `429` body is `{"retry_after": …}`), and the API page's signatures are compared with the package's source by the example app's tests.

## [0.17.0] - 2026-12-01

### Changed
- Requires the `poli-page` SDK 0.17 (`poli-page>=0.17,<0.18`) and passes the Poli Page API contract v0.17.0. The package skips 0.16. The API now answers `API_KEY_EXPIRED` (401, not retried: create a new key in the dashboard and update `POLI_PAGE_API_KEY`) and `PROJECT_OUT_OF_SCOPE` (403, not retried: use a key that includes the project); `INVALID_API_KEY` also covers a revoked key, a deleted environment and a disabled or deleted service account. The SDK classifies these errors; the package maps no error codes itself, so it needs no code change.

## [0.15.0] - 2026-11-17

### Changed
- Requires the `poli-page` SDK 0.15 (`poli-page>=0.15,<0.16`) and passes the Poli Page API contract v0.15.0. The contract's integration cases (`impl.*`) are unchanged from v0.13.0.

## [0.13.0] - 2026-11-04

First release on PyPI. It requires the `poli-page` SDK 0.13 (`poli-page>=0.13,<0.14`) and passes the Poli Page API contract v0.13.0. The package shares its major.minor with the Poli Page API, so its first version is 0.13.0; a 0.11.0 was prepared and never published. The Changed, Removed and Fixed entries below describe changes made while it was prepared.

### Added
- `PoliPageSettings(BaseSettings)` — pydantic-settings reader for
  `POLI_PAGE_API_KEY` / `POLI_PAGE_BASE_URL` / `POLI_PAGE_TIMEOUT` /
  `POLI_PAGE_MAX_RETRIES` / `POLI_PAGE_RETRY_DELAY`. Validates the
  `POLI_PAGE_TIMEOUT`, `POLI_PAGE_MAX_RETRIES` and `POLI_PAGE_RETRY_DELAY`
  ranges at construction time; a key that does not match
  `pp_{environment}_{32 hex}` logs one warning.
- `get_poli_page_client()` — `@lru_cache(maxsize=1)` memoised factory,
  the canonical `Depends(...)` target. Tests inject mocks via
  `app.dependency_overrides[get_poli_page_client]`.
- `PoliPageDependency` — class-based dependency for per-router clients
  or explicit settings overrides.
- `PdfResponse`, `PdfStreamResponse`, `PreviewResponse`,
  `DocumentRedirectResponse` — Starlette response subclasses with
  correct `Content-Type`, RFC 5987-encoded `Content-Disposition`,
  `Cache-Control: no-store, private`, and `X-Content-Type-Options:
  nosniff`. PDF responses accept `inline=True` to flip the disposition.
- `poli_page_exception_handler` — answers a `PoliPageError` with the
  SDK's `to_payload()` body and its status (503 `network_error`, 504
  `timeout`, 502 `invalid_response`, 500 when none, as for
  `invalid_options` and `io_error`); any other exception is re-raised.
  `setup_poli_page` registers it by default;
  `app.add_exception_handler(PoliPageError, poli_page_exception_handler)`
  registers it by hand.
- `poli_page_lifespan` — async context manager for
  `FastAPI(lifespan=...)` that warms the client at startup and closes
  it (plus clears the factory cache) at shutdown.
- `example-app/` — runnable FastAPI demo with an interactive dashboard
  at `GET /` exercising every SDK feature.
- `setup_poli_page(app, *, error_handler=True)`: wraps the app's lifespan in `poli_page_lifespan` (the app's own lifespan and startup/shutdown handlers still run) and registers the error handler, on by default. A `PoliPageError` a route lets through answers `application/json` with the SDK's `to_payload()` body, `{code, message, status, requestId}`, and its `status` (`503` for `network_error`, `504` for `timeout`, `502` for `invalid_response`, `500` when the error has none). `error_handler=False` turns it off.
- `PdfStreamResponse` accepts the SDK stream as is (`PdfStreamResponse(client.render.pdf_stream(input))`): it enters the stream at once, so a render or download error raises in the route and reaches the error handler, and closes it when the response ends: read to the end, failed, or the client disconnected. Iterators are still accepted.
- `app = FastAPI()` + `setup_poli_page(app)` sets up both the lifespan and the error handler; `poli_page_lifespan` and `poli_page_exception_handler` stay available to wire by hand. `setup_poli_page` raises `RuntimeError` if the app has already started.
- Contract tests: `example-app/tests/test_contract.py` runs the API contract's integration cases (`impl.*`) against the example app. CI runs them against the pinned `poli-page/api-contract` v0.13.0, including `impl.invalid-response`, and Dependabot proposes each new contract version.
- Release workflow (`.github/workflows/release.yml`): a `vX.Y.Z` tag runs the test suite against the pinned API contract, publishes the wheel and sdist to PyPI through Trusted Publishing, and creates the GitHub Release. Before that, the version's major.minor must be the pinned API contract's (a stable contract tag on the pinned commit, not the comment next to it) and the required `poli-page` SDK's (`scripts/check-release-versions.sh`); the error names both versions. See `RELEASING.md`.

### Changed (breaking)
- `PoliPageSettings` accepts environment keys (`pp_{environment}_{32 lowercase hex}`, for example `pp_sandbox_…`, `pp_live_…`, `pp_staging_…`). It no longer raises on a key that is not `pp_test_…` / `pp_live_…`: a missing or empty `POLI_PAGE_API_KEY` still fails when the client is built, any other value is accepted, and a value that does not match the key format logs one warning that shows no part of the key (not even its `pp_{environment}_` prefix) before the API decides. An explicit `PoliPageSettings(api_key=None)` or `api_key=""` leaves the SDK to read `POLI_PAGE_API_KEY`, and that value gets the same check.
- Requires the `poli-page` SDK 0.13 (`poli-page>=0.13,<0.14`, from PyPI), with environment API keys and no template versions: render inputs carry no `version` and `render.preview` is gone. A missing key raises the SDK's `PoliPageError` with the message `apiKey is required` (code `invalid_options`). With SDK 0.13, a 2xx from the API whose body is not JSON (usually from a proxy) raises `InvalidResponseError`, code `invalid_response` (it was a raw `json.JSONDecodeError`), which the error handler answers `502`; a `render_to_file()` that cannot write its file raises `io_error` (it was the `OSError` itself), answered `500` with `"status": null`; and the PDF download is bounded by the `timeout` setting (an idle timeout for `render.pdf_stream`), a download that outlasts it raising `DOWNLOAD_FAILED`.
- `poli_page_exception_handler` answers with the SDK's `to_payload()` body as is: an error with no status answers `500` with `"status": null` in the body (it used to copy `500` into the body). Any exception that is not a `PoliPageError` is re-raised instead of being answered as a hand-built `{"code": "UNKNOWN", …}`.
- `PreviewResponse` is documented for `client.documents.preview` (the stored HTML of a rendered document).
- Example app: no `version` in any render; `GET /errors/not-found` (template `does-not-exist`, `404 TEMPLATE_NOT_FOUND`) replaces `GET /errors/bad-version`. The app is set up with `setup_poli_page(app)`, so that route answers through the default error handler. `GET /render/stream` passes the SDK stream to `PdfStreamResponse`, so a render error answers the handler's JSON instead of a `200` PDF with an empty body. The app loads `example-app/.env` instead of a `.env` above the repository.
- The integration test runs only with a sandbox key (`pp_sandbox_…`).

### CI
- The live API job runs on `main` (and on demand) against the production API with the sandbox key from the `POLI_PAGE_API_KEY` secret, and skips with a notice when the key is absent or not a `pp_sandbox_` key. It passes the optional `POLI_PAGE_BASE_URL` secret to the integration test (unset: the SDK default).

### Removed
- Example app: `GET /render/preview` and its dashboard button (`render.preview` no longer exists in the SDK).

### Fixed
- `PdfStreamResponse` closes the SDK stream before it runs its `background` task. After a
  client disconnect, the stream's connection used to stay open until the task finished.
- `PdfResponse` / `PdfStreamResponse`: the `Content-Disposition` filename is now escaped per RFC 6266 / RFC 9110 (`\` and `"` as quoted-pairs, ASCII fallback included) and stripped of control characters (CR/LF, TAB, DEL, C1), so a filename can no longer break the header or inject parameters.

### Compatibility
- Python 3.11, 3.12, 3.13
- FastAPI `^0.100`, `^0.110`
- Pydantic v2 + pydantic-settings v2
- `poli-page>=0.13,<0.14`

[Unreleased]: https://github.com/poli-page/fastapi/compare/v0.17.0...HEAD
[0.17.0]: https://github.com/poli-page/fastapi/compare/v0.15.0...v0.17.0
[0.15.0]: https://github.com/poli-page/fastapi/compare/v0.13.0...v0.15.0
[0.13.0]: https://github.com/poli-page/fastapi/releases/tag/v0.13.0
