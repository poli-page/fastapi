from fastapi import Request
from fastapi.responses import JSONResponse


def poli_page_exception_handler(request: Request, exc: Exception) -> JSONResponse: ...
