from fastapi import FastAPI

from app.api.internal import router as internal_router
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.core.lifespan import lifespan
from app.core.middleware import RequestContextMiddleware

settings = get_settings()
app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    lifespan=lifespan,
)
app.add_middleware(RequestContextMiddleware)
register_error_handlers(app)
app.include_router(api_router, prefix=settings.api_prefix)
app.include_router(internal_router, prefix="/internal/v1")


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": app.version,
    }
