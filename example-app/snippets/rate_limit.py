# main.py
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse, Response
from poli_page import PoliPage, RateLimitError

from poli_page_fastapi import PdfResponse, get_poli_page_client, setup_poli_page

app = FastAPI()
setup_poli_page(app)

Client = Annotated[PoliPage, Depends(get_poli_page_client)]


@app.get("/invoice/{invoice_id}.pdf")
def invoice_pdf(invoice_id: str, client: Client) -> Response:
    try:
        pdf = client.render.pdf(
            {
                "project": "billing",
                "template": "invoice",
                "data": {"invoiceNumber": invoice_id},
            }
        )
    except RateLimitError as exc:
        retry_after = exc.response.headers.get("Retry-After") if exc.response else None
        return JSONResponse(status_code=429, content={"retry_after": retry_after})
    return PdfResponse(pdf, filename=f"invoice-{invoice_id}.pdf")
