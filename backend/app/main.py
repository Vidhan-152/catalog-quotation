from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.middleware import RequestIDMiddleware
from app.api.routers.catalogs import router as catalogs_router
from app.api.routers.orders import router as orders_router
from app.api.routers.products import router as products_router
from app.api.routers.quotations import router as quotations_router
from app.api.routers.search import router as search_router
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.core.logging import setup_logging


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging(settings)
    app = FastAPI(title="Catalog Questions")
    app.add_middleware(RequestIDMiddleware)
    if settings.CORS_ALLOWED_ORIGINS:
        app.add_middleware(
            CORSMiddleware, allow_origins=settings.CORS_ALLOWED_ORIGINS,
            allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["*"],
        )
    register_error_handlers(app)
    app.include_router(catalogs_router)
    app.include_router(products_router)
    app.include_router(search_router)
    app.include_router(orders_router)
    app.include_router(quotations_router)
    return app


app = create_app()