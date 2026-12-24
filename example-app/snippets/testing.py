# tests/test_invoice.py
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from main import app
from poli_page import NotFoundError

from poli_page_fastapi import get_poli_page_client


def test_invoice_pdf() -> None:
    fake = MagicMock()
    fake.render.pdf.return_value = b"%PDF-1.7"
    app.dependency_overrides[get_poli_page_client] = lambda: fake
    try:
        response = TestClient(app).get("/invoice/INV-001.pdf")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == 'attachment; filename="invoice-INV-001.pdf"'
    fake.render.pdf.assert_called_once_with(
        {
            "project": "billing",
            "template": "invoice",
            "data": {"invoiceNumber": "INV-001"},
        }
    )


def test_missing_template_is_a_404_json() -> None:
    fake = MagicMock()
    fake.render.pdf.side_effect = NotFoundError(
        "Template 'invoice' not found in project 'billing'.",
        code="TEMPLATE_NOT_FOUND",
        status=404,
        request_id="req_123",
    )
    app.dependency_overrides[get_poli_page_client] = lambda: fake
    try:
        response = TestClient(app).get("/invoice/INV-001.pdf")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 404
    assert response.json() == {
        "code": "TEMPLATE_NOT_FOUND",
        "message": "Template 'invoice' not found in project 'billing'.",
        "status": 404,
        "requestId": "req_123",
    }
