# main.py
from typing import Annotated

from fastapi import Depends, FastAPI
from poli_page import PoliPage, RenderInput

from poli_page_fastapi import (
    DocumentRedirectResponse,
    PdfResponse,
    PdfStreamResponse,
    PreviewResponse,
    get_poli_page_client,
    setup_poli_page,
)

app = FastAPI()
setup_poli_page(app)

Client = Annotated[PoliPage, Depends(get_poli_page_client)]
INPUT: RenderInput = {
    "project": "billing",
    "template": "invoice",
    "data": {"invoiceNumber": "INV-001"},
}


@app.get("/invoice.pdf", response_class=PdfResponse)
def invoice(client: Client) -> PdfResponse:
    return PdfResponse(client.render.pdf(INPUT), filename="invoice-INV-001.pdf", inline=True)


@app.get("/invoice-stream.pdf", response_class=PdfStreamResponse)
def invoice_stream(client: Client) -> PdfStreamResponse:
    return PdfStreamResponse(client.render.pdf_stream(INPUT), filename="invoice-INV-001.pdf")


@app.get("/documents/{document_id}")
def stored_pdf(document_id: str, client: Client) -> DocumentRedirectResponse:
    return DocumentRedirectResponse(client.documents.get(document_id).presigned_pdf_url)


@app.get("/documents/{document_id}/preview")
def stored_preview(document_id: str, client: Client) -> PreviewResponse:
    return PreviewResponse(client.documents.preview(document_id).html)
