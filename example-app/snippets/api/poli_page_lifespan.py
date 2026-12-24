from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI


@asynccontextmanager
async def poli_page_lifespan(app: FastAPI) -> AsyncIterator[None]: ...
