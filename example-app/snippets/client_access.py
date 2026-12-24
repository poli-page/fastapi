# main.py
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.concurrency import run_in_threadpool
from poli_page import PoliPage

from poli_page_fastapi import PdfResponse, get_poli_page_client, setup_poli_page

app = FastAPI()
setup_poli_page(app)

Client = Annotated[PoliPage, Depends(get_poli_page_client)]


@app.get("/welcome.pdf")
async def welcome(client: Client) -> PdfResponse:
    pdf = await run_in_threadpool(
        client.render.pdf,
        {"project": "getting-started", "template": "welcome", "data": {"name": "World"}},
    )
    return PdfResponse(pdf, filename="welcome.pdf")
