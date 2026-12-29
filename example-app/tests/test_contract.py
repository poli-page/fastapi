"""The example app against the Poli Page API contract (https://github.com/poli-page/api-contract).

CI copies the pinned `contract.json` with the `poli-page/api-contract` action and sets
`POLI_CONTRACT` to its path. Each `kind: "impl"` case runs against this example app:

- a local HTTP server on 127.0.0.1 answers the case's `responses` in order and records each
  request;
- the app's SDK is pointed at it through the integration's own settings
  (`POLI_PAGE_BASE_URL`, with a sandbox test key in `POLI_PAGE_API_KEY`), read by
  `PoliPageSettings` when the app's lifespan builds the client;
- the case's `request` goes through FastAPI's `TestClient` (lifespan on, redirects not
  followed), and the app's answer (status, `Location`, media type and body: parsed JSON,
  text, or bytes) and the SDK's recorded requests are compared with `expect`.

The SDK keeps its default retry settings: the cases count its attempts. `kind: "sdk"` cases
are the SDK's own and are ignored here. The answer's JSON is the error handler's
`to_payload()` body, compared as is: no `policy.normalizations` entry applies to it.

Every case must pass: `test_every_case_passed` compares the ids that passed with the ids of
the contract's `impl` cases, so it also fails after a filtered run that leaves some out.

The demo manifest's calls must be the contract's demo routes (`implDemo`, plus
`render_to_file` and the error one), both ways: the contract repo's `check-consumer.py` checks
them. It is downloaded with `curl` at the commit `api-contract.pin` names. Its `docs` command
checks that `README.md` and the docs site each name every `implDemo` route, and that an
`api-contract.pin` moved since the last release has a `CHANGELOG.md` entry.

Locally, from `example-app/`: `POLI_CONTRACT=/path/to/contract.json uv run pytest`. Without
it the module fails.
"""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient
from main import STATIC_DIR, app
from mock_api import TEST_API_KEY, ContractError, RecordedRequest, mock_api, substitute

KNOWN_FORMAT_VERSION = 6
_REPO_ROOT = Path(__file__).resolve().parents[2]
_REPO_URL = "https://github.com/poli-page/fastapi"
_CLONE_ATTEMPTS = 4


def _load_contract(path: str) -> dict[str, Any]:
    try:
        parsed: object = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ContractError(f"POLI_CONTRACT={path} cannot be read as JSON: {exc}") from exc
    if not isinstance(parsed, dict) or "formatVersion" not in parsed:
        raise ContractError(f"{path} is not a contract.json: it has no formatVersion")
    contract = cast(dict[str, Any], parsed)
    if contract["formatVersion"] != KNOWN_FORMAT_VERSION:
        raise ContractError(
            f"contract.json formatVersion {contract['formatVersion']!r} is not supported "
            f"(this test reads format {KNOWN_FORMAT_VERSION}): update tests/test_contract.py"
        )
    return contract


# ---------------------------------------------------------------------------
# Comparing one case
# ---------------------------------------------------------------------------

_UUID_V4 = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")


def _describe_requests(
    recorded: Sequence[RecordedRequest], expected: Sequence[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """The recorded requests in the shape of `expect.requests`.

    A field that breaks the expectation keeps the observed value, so the diff shows it. A
    request body is described (as `json`) only where the expectation at that position has one.
    """
    first_key: str | None = None
    out: list[dict[str, Any]] = []
    for position, req in enumerate(recorded):
        authorization = req.headers.get("authorization")
        if authorization is None:
            auth = "none"
        elif authorization == f"Bearer {TEST_API_KEY}":
            auth = "bearer"
        else:
            auth = f"unexpected Authorization: {authorization}"
        key = req.headers.get("idempotency-key")
        if key is None:
            idempotency_key = "absent"
        elif not _UUID_V4.match(key):
            idempotency_key = f"not a lowercase UUID v4: {key}"
        else:
            first_key = first_key or key
            idempotency_key = "stable" if key == first_key else f"changed: {first_key} then {key}"
        described: dict[str, Any] = {
            "method": req.method,
            "path": req.path,
            "auth": auth,
            "idempotencyKey": idempotency_key,
        }
        if position < len(expected) and "json" in expected[position]:
            try:
                described["json"] = json.loads(req.body)
            except ValueError:
                described["json"] = f"body is not JSON: {req.body[:200]!r}"
        out.append(described)
    return out


def _media_type(content_type: str | None) -> str | None:
    """The media type of a Content-Type, without parameters such as charset."""
    if content_type is None:
        return None
    return content_type.split(";", 1)[0].strip().lower()


def _run_case(case: Mapping[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    substitute(case, "http://127.0.0.1")  # an unknown placeholder fails before any request
    with mock_api(cast(list[Mapping[str, Any]], case["responses"]), monkeypatch) as server:
        request = cast(Mapping[str, Any], substitute(case["request"], server.origin))
        # The `with` block runs the app's lifespan, which builds the client from the env.
        with TestClient(app, raise_server_exceptions=False) as client:
            response = client.request(
                cast(str, request["method"]), cast(str, request["path"]), follow_redirects=False
            )

    expect = cast(dict[str, Any], substitute(case["expect"], server.origin))
    actual: dict[str, Any] = {"status": response.status_code}
    if "location" in expect:
        actual["location"] = response.headers.get("location")
    if "contentType" in expect:
        actual["contentType"] = _media_type(response.headers.get("content-type"))
    if "text" in expect:
        actual["text"] = response.content.decode(errors="replace")
    if "base64" in expect:
        actual["base64"] = base64.b64encode(response.content).decode()
    if "json" in expect:
        try:
            actual["json"] = response.json()
        except ValueError:
            actual["json"] = f"body is not JSON: {response.content[:200]!r}"
    if "requests" in expect:
        actual["requests"] = _describe_requests(server.requests, expect["requests"])
    assert actual == expect


# ---------------------------------------------------------------------------
# Cloning the release history
# ---------------------------------------------------------------------------


def _clone_history(url: str, directory: Path, sleep: Callable[[float], None] = time.sleep) -> str:
    """The git directory of a clone of `url`, without a checkout, made under `directory`.

    GitHub can refuse a clone for a moment (a 403 in CI), so a failed one is tried again, each
    time into a new directory.
    """
    attempt = 1
    while True:
        target = directory / f"clone-{attempt}"
        command = ["git", "clone", "--quiet", "--no-checkout", url, str(target)]
        try:
            subprocess.run(command, check=True, timeout=120)
            return str(target / ".git")
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            if attempt == _CLONE_ATTEMPTS:
                raise
        sleep(2**attempt)
        attempt += 1


# ---------------------------------------------------------------------------
# Suite
# ---------------------------------------------------------------------------

_CONTRACT_PATH = os.environ.get("POLI_CONTRACT")

if not _CONTRACT_PATH:

    def test_poli_contract_is_set() -> None:
        pytest.fail(
            "POLI_CONTRACT is not set: give it the path of the contract.json of the commit "
            "api-contract.pin names"
        )

else:
    CONTRACT = _load_contract(_CONTRACT_PATH)
    CONTRACT_FILE = Path(_CONTRACT_PATH).resolve()  # check-consumer.py runs from the root
    ALL_CASES = cast(list[dict[str, Any]], CONTRACT["cases"])
    IMPL_CASES = [c for c in ALL_CASES if c.get("kind") == "impl"]
    PASSED: set[str] = set()

    def test_contract_has_impl_cases_and_known_kinds() -> None:
        assert IMPL_CASES, 'the contract has no kind "impl" case'
        unknown = [c.get("kind") for c in ALL_CASES if c.get("kind") not in ("sdk", "impl")]
        assert unknown == [], 'case kinds other than "sdk" and "impl"'

    @pytest.mark.parametrize("case", [pytest.param(c, id=c["id"]) for c in IMPL_CASES])
    def test_case(case: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
        _run_case(case, monkeypatch)
        PASSED.add(case["id"])

    # Keep this test after `test_case`: pytest runs a module's tests in file order.
    def test_every_case_passed() -> None:
        assert sorted(PASSED ^ {c["id"] for c in IMPL_CASES}) == [], "impl cases that did not pass"

    @pytest.fixture(scope="module")
    def check_consumer(tmp_path_factory: pytest.TempPathFactory) -> Path:
        """The contract repo's `check-consumer.py`, at the commit `api-contract.pin` names.

        It reads the `contract.json` that `POLI_CONTRACT` names, the same file as this suite.
        """
        pin = _REPO_ROOT / "api-contract.pin"
        commit = pin.read_text(encoding="utf-8").split()[0]
        url = f"https://raw.githubusercontent.com/poli-page/api-contract/{commit}/check-consumer.py"
        script = tmp_path_factory.mktemp("mirror") / "check-consumer.py"
        retry = ["--retry", "12", "--retry-delay", "5", "--retry-max-time", "90"]
        subprocess.run(["curl", "-fsSL", *retry, "-o", str(script), url], check=True)
        return script

    def _check(script: Path, *args: str, **env: str) -> tuple[int, str]:
        run = subprocess.run(
            [sys.executable, str(script), *args],
            cwd=_REPO_ROOT,
            env={**os.environ, "POLI_CONTRACT": str(CONTRACT_FILE), **env},
            capture_output=True,
            text=True,
            check=False,
        )
        return run.returncode, run.stdout + run.stderr

    @pytest.mark.parametrize(
        ("extra_calls", "problems"),
        [
            pytest.param([], [], id="the-demo-manifest"),
            pytest.param(
                [{"call": "not.a.call", "method": "GET", "route": "/not-a-route"}],
                ["not in the contract: not.a.call GET /not-a-route"],
                id="an-extra-demo-route",
            ),
        ],
    )
    def test_demo_manifest_is_the_contract_demo_routes(
        extra_calls: list[dict[str, str]],
        problems: list[str],
        check_consumer: Path,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # A relative path resolves against pytest's directory, not the one the script runs in.
        monkeypatch.setenv("POLI_CONTRACT", "relative/contract.json")
        manifest = json.loads((STATIC_DIR / "demo-manifest.json").read_text(encoding="utf-8"))
        manifest["calls"] += extra_calls
        checked = tmp_path / "demo-manifest.json"
        checked.write_text(json.dumps(manifest), encoding="utf-8")

        output = "".join(f"{checked}: {problem}\n" for problem in problems)
        assert _check(check_consumer, "manifest", str(checked)) == (int(bool(problems)), output)

    @pytest.fixture(scope="module")
    def release_history(tmp_path_factory: pytest.TempPathFactory) -> str:
        """The git directory `check-consumer.py docs` reads the release tags from.

        The repo's own, unless it is shallow, as CI's checkout is: then that of a full clone.
        """
        shallow, git_dir = subprocess.run(
            ["git", "rev-parse", "--is-shallow-repository", "--absolute-git-dir"],
            cwd=_REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.splitlines()
        if shallow == "false":
            return git_dir
        return _clone_history(_REPO_URL, tmp_path_factory.mktemp("history"))

    @pytest.mark.parametrize(
        ("failures", "cloned"),
        [
            pytest.param(1, True, id="refused-once"),
            pytest.param(_CLONE_ATTEMPTS, False, id="refused-every-time"),
        ],
    )
    def test_history_clone_is_retried(failures: int, cloned: bool, tmp_path: Path) -> None:
        source = tmp_path / "source"  # not a repository until the last refused attempt
        waits: list[float] = []

        def wait(seconds: float) -> None:
            waits.append(seconds)
            if cloned and len(waits) == failures:
                subprocess.run(["git", "init", "--quiet", str(source)], check=True)

        if cloned:
            assert Path(_clone_history(str(source), tmp_path, wait), "HEAD").is_file()
            assert len(waits) == failures
        else:
            with pytest.raises(subprocess.CalledProcessError):
                _clone_history(str(source), tmp_path, wait)
            assert len(waits) == failures - 1

    @pytest.mark.parametrize(
        ("extra_routes", "problems"),
        [
            pytest.param({}, [], id="the-readme-and-the-docs"),
            pytest.param(
                {"not.a.call": {"method": "GET", "path": "/not-a-route"}},
                [
                    "README.md: GET /not-a-route is not documented",
                    "docs/src/content/docs: GET /not-a-route is not documented",
                ],
                id="an-undocumented-demo-route",
            ),
        ],
    )
    def test_docs_document_every_demo_route(
        extra_routes: dict[str, dict[str, str]],
        problems: list[str],
        check_consumer: Path,
        release_history: str,
        tmp_path: Path,
    ) -> None:
        contract = CONTRACT_FILE
        if extra_routes:
            contract = tmp_path / "contract.json"
            routes = {**CONTRACT["implDemo"], **extra_routes}
            contract.write_text(json.dumps({**CONTRACT, "implDemo": routes}), encoding="utf-8")

        result = _check(
            check_consumer, "docs", GIT_DIR=release_history, POLI_CONTRACT=str(contract)
        )

        output = "".join(f"{problem}\n" for problem in problems)
        assert result == (int(bool(problems)), output)

    def test_sdk_pin_tests_the_pinned_contract(check_consumer: Path) -> None:
        assert _check(check_consumer, "pins", "--sdk", "poli-page/sdk-python") == (0, "")
