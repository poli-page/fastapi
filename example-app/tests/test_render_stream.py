"""`GET /render/stream`: an SDK error answers the error handler's JSON, not a started PDF."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any

import pytest
from fastapi.testclient import TestClient
from main import app
from mock_api import DESCRIPTOR, PDF, PDF_STEPS, MockServer, mock_api


def _get_stream(
    responses: Sequence[Mapping[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> tuple[Any, bytes, MockServer]:
    with (
        mock_api(responses, monkeypatch) as server,
        TestClient(app, raise_server_exceptions=False) as client,
    ):
        response = client.get("/render/stream")
    return response, response.content, server


def test_streams_the_pdf(monkeypatch: pytest.MonkeyPatch) -> None:
    response, body, server = _get_stream(PDF_STEPS, monkeypatch)

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == 'inline; filename="welcome-stream.pdf"'
    assert body == PDF
    assert [(r.method, r.path) for r in server.requests] == [
        ("POST", "/v1/render"),
        ("GET", "/storage/doc_abc123.pdf"),
    ]


@pytest.mark.parametrize(
    ("responses", "status", "payload"),
    [
        pytest.param(
            [
                {
                    "status": 404,
                    "headers": {"x-request-id": "req_stream_404"},
                    "json": {
                        "error": "TEMPLATE_NOT_FOUND",
                        "detail": "Template 'welcome' not found in project 'getting-started'.",
                        "requestId": "req_stream_404",
                    },
                }
            ],
            404,
            {
                "code": "TEMPLATE_NOT_FOUND",
                "message": "Template 'welcome' not found in project 'getting-started'.",
                "status": 404,
                "requestId": "req_stream_404",
            },
            id="render-404",
        ),
        pytest.param(
            [{"fault": "drop"}, {"fault": "drop"}, {"fault": "drop"}],
            503,
            {
                "code": "network_error",
                "message": "Network request failed",
                "status": 503,
                "requestId": None,
            },
            id="network-error",
        ),
        pytest.param(
            [{"status": 200, "json": DESCRIPTOR}, {"status": 403, "text": "AccessDenied"}],
            403,
            {
                "code": "DOWNLOAD_FAILED",
                "message": "Failed to download PDF: HTTP 403",
                "status": 403,
                "requestId": None,
            },
            id="download-403",
        ),
    ],
)
def test_sdk_error_answers_the_error_handler_json(
    responses: list[dict[str, Any]],
    status: int,
    payload: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    response, body, _ = _get_stream(responses, monkeypatch)

    assert response.status_code == status
    assert response.headers["content-type"] == "application/json"
    assert "content-disposition" not in response.headers
    assert json.loads(body) == payload
