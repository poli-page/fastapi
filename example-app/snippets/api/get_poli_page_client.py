from functools import lru_cache

from poli_page import PoliPage


@lru_cache(maxsize=1)
def get_poli_page_client() -> PoliPage: ...
