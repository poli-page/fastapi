# main.py
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI
from poli_page import PoliPage, PoliPageError, RetryEvent

from poli_page_fastapi import PdfResponse, PoliPageDependency, poli_page_exception_handler

logger = logging.getLogger("poli_page")


def log_retry(event: RetryEvent) -> None:
    logger.warning("retry %s in %.0fms: %s", event.attempt, event.delay_ms, event.reason.code)


def log_error(error: PoliPageError) -> None:
    logger.error("%s request_id=%s: %s", error.code, error.request_id or "-", error.message)


observed = PoliPageDependency(
    client=PoliPage(
        api_key=os.environ["POLI_PAGE_API_KEY"],
        on_retry=log_retry,
        on_error=log_error,
    ),
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    observed.close()


app = FastAPI(lifespan=lifespan)
app.add_exception_handler(PoliPageError, poli_page_exception_handler)

Client = Annotated[PoliPage, Depends(observed)]


@app.get("/welcome.pdf")
def welcome(client: Client) -> PdfResponse:
    pdf = client.render.pdf(
        {"project": "getting-started", "template": "welcome", "data": {"name": "World"}}
    )
    return PdfResponse(pdf, filename="welcome.pdf")
