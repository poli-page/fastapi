# main.py
from fastapi import FastAPI

from poli_page_fastapi import setup_poli_page

app = FastAPI()
setup_poli_page(app, error_handler=False)
