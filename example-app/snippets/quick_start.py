# main.py
from typing import Annotated

from fastapi import Depends, FastAPI
from poli_page import PoliPage

from poli_page_fastapi import PdfResponse, get_poli_page_client, setup_poli_page

app = FastAPI()
setup_poli_page(app)  # client lifespan + error handler

Client = Annotated[PoliPage, Depends(get_poli_page_client)]


@app.get("/invoice/{invoice_id}.pdf", response_class=PdfResponse)
def invoice_pdf(invoice_id: str, client: Client) -> PdfResponse:
    pdf = client.render.pdf(
        {
            "project": "billing",
            "template": "invoice",
            "data": {"invoiceNumber": invoice_id},
        }
    )
    return PdfResponse(pdf, filename=f"invoice-{invoice_id}.pdf")
