# poli-page-fastapi — example app

Self-contained FastAPI app that exercises every method of the Poli Page SDK
via the `poli-page-fastapi` package. The home page (`GET /`) is an
demo explorer: pick a call, edit its fields, run it, see its code and result.

## Run

```bash
cd example-app
uv sync
uv run uvicorn main:app --reload --port 8000
```

Then open <http://localhost:8000>.

## Env

Set `POLI_PAGE_API_KEY` to a sandbox key (`pp_sandbox_...`) in your shell or in
`example-app/.env`. `POLI_PAGE_BASE_URL` is optional. Real
shell exports always win.

The demo renders the `getting-started` project's `welcome` template, which every
organization has in its `sandbox` environment. The key selects the environment, so
no render sends a version.

## Routes

| Path                          | Method | SDK feature                          |
| ----------------------------- | ------ | ------------------------------------ |
| `/`                           | GET    | Demo explorer (`poli-demo/`)         |
| `/demo-manifest.json`         | GET    | The explorer's manifest: its calls and their code (`static/demo-manifest.json`) |
| `/render/pdf`                 | GET    | `client.render.pdf`                  |
| `/render/stream`              | GET    | `client.render.pdf_stream`           |
| `/render/preview`             | GET    | `client.render.preview`              |
| `/render/file`                | POST   | `poli_page.fs.render_to_file`        |
| `/documents`                  | POST   | `client.render.document`             |
| `/documents/{id}`             | GET    | `client.documents.get` (302)         |
| `/documents/{id}/thumbnails`  | GET    | `client.documents.thumbnails`        |
| `/documents/{id}/preview`     | GET    | `client.documents.preview`           |
| `/documents/{id}/proof`       | GET    | `client.documents.proof`             |
| `/documents/{id}/verify`      | GET    | `client.documents.get` then `client.documents.verify` (409 when the API sent no SHA-256) |
| `/me`                         | GET    | `client.auth.whoami`                 |
| `/documents/{id}`             | DELETE | `client.documents.delete`            |
| `/errors/not-found`           | GET    | Renders template `does-not-exist` and lets the error through: the default error handler answers `404` with the `to_payload()` body, `{code: "TEMPLATE_NOT_FOUND", message, status, requestId}` |

The five render routes (`/render/pdf`, `/render/stream`, `/render/preview`, `/render/file`, `POST /documents`)
take the optional query parameters `project`, `template` and `name` (defaults
`getting-started`, `welcome` and `SDK Demo`): the SDK input is
`{project, template, data: {name}}`. `/documents/{id}/thumbnails` takes `shortSide` (an integer,
the short side of each page in pixels), `width` (its deprecated name: the API refuses both
together) and `format` (`png`, `jpeg` or `webp`), all optional: only those given are sent, and
the API's defaults apply to the others. The explorer's Thumbnails call sends `width`: its
vendored kit has no `shortSide` field yet. A bad value answers `400` with
`{code: "VALIDATION_ERROR", message, status, requestId}`.

The routes that answer an SDK result use the API's field names, in camelCase (`documentId`,
`presignedPdfUrl`); your `metadata` keys are answered as you sent them.
`POST /documents` answers the document's descriptor plus `id` (the same value as `documentId`), and the thumbnails route answers an array.

Known gap: `GET /documents/{id}` answers a `302` to a presigned storage URL. The explorer
runs its calls with `fetch`, which follows that redirect in CORS mode, so the Get call fails
in the explorer ("Failed to fetch") when the storage host sends no
`Access-Control-Allow-Origin`. Open the route in the browser's address bar instead. This is
not checked against a sandbox key yet.

The app calls `setup_poli_page(app)`: the client is built at startup and closed at
shutdown, and an uncaught `PoliPageError` answers its `to_payload()` JSON.

## Snippets

`snippets/` holds the Python code that the root `README.md` and nine pages of the docs site show, one file per snippet: the pages embed the files and the README links to them. `tests/test_snippets.py` runs each one, against the mock API where it calls Poli Page. The files in `snippets/api/` are the signatures of the docs site's API page: they are not run, the same test compares them with the package's source.

## Contract tests

`tests/test_contract.py` runs the integration cases of the
[Poli Page API contract](https://github.com/poli-page/api-contract) against this app,
with its SDK pointed at a local mock server. Every case must pass, and the test fails without
`POLI_CONTRACT`. It also checks that the explorer's manifest makes exactly the contract's demo
calls, plus `render_to_file` and the error one, with the contract repo's `check-consumer.py`,
which it downloads with `curl` at the commit `api-contract.pin` names. The script's `docs` command also checks there that the root `README.md` and the docs site name every demo route, and that a moved `api-contract.pin` has a `CHANGELOG.md` entry; in a shallow clone the test clones the repository to read the release tags:

```bash
uv sync
POLI_CONTRACT=<path to contract.json> uv run pytest
```
