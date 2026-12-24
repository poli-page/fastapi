from pydantic_settings import BaseSettings


class PoliPageSettings(BaseSettings):
    api_key: str | None
    base_url: str | None
    timeout: float | None
    max_retries: int | None
    retry_delay: float | None
