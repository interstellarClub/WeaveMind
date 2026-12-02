from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import ensure_runtime_directories, get_settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Own process-scoped infrastructure resources here.

    LadybugDB will be opened exactly once by the API process in stage 2. The
    lifespan boundary is established now so probes and later repositories share
    the same lifecycle contract.
    """
    ensure_runtime_directories(get_settings())
    app.state.ready = True
    try:
        yield
    finally:
        app.state.ready = False

