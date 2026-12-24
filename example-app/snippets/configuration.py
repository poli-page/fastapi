# main.py
import os
from typing import Annotated

from fastapi import Depends, FastAPI
from poli_page import PoliPage

from poli_page_fastapi import PoliPageDependency, PoliPageSettings, setup_poli_page

app = FastAPI()
setup_poli_page(app)

sandbox = PoliPageDependency(
    settings=PoliPageSettings(api_key=os.environ["POLI_PAGE_API_KEY"], timeout=30),
)


@app.get("/health/poli-page")
def health(client: Annotated[PoliPage, Depends(sandbox)]) -> dict[str, str]:
    return {"client": type(client).__name__}
