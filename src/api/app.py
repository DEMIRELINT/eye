"""FastAPI uygulamasini olusturur ve route'lari baglar.

Calistirma (gelistirme):
    uvicorn src.api.app:create_app --factory --reload
"""

from fastapi import FastAPI

from src.api.routes import router
from src.config import get_settings


def create_app() -> FastAPI:
    """FastAPI uygulamasini olusturup route'lari bagli halde dondurur."""
    settings = get_settings()
    app = FastAPI(title=settings.project_name)
    app.include_router(router)
    return app
