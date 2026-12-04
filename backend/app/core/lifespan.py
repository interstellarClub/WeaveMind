import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from sqlalchemy import select

from app.core.config import ensure_runtime_directories, get_settings
from app.repositories.ladybug.database import GraphStore
from app.repositories.sql.models import User
from app.repositories.sql.session import SessionLocal
from app.services.autonomy_service import AutonomyService
from app.services.graph_service import GraphService
from app.services.topic_service import TopicService

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Own process-scoped infrastructure resources here.

    LadybugDB will be opened exactly once by the API process in stage 2. The
    lifespan boundary is established now so probes and later repositories share
    the same lifecycle contract.
    """
    ensure_runtime_directories(get_settings())
    graph_store = GraphStore(get_settings().ladybug_database_path)
    await graph_store.initialize()
    app.state.graph_store = graph_store
    app.state.ready = True
    autonomy_task = None
    if get_settings().autonomy_enabled:
        autonomy_task = asyncio.create_task(_run_autonomy_scan(graph_store))
    try:
        yield
    finally:
        app.state.ready = False
        if autonomy_task is not None:
            autonomy_task.cancel()
            with suppress(asyncio.CancelledError):
                await autonomy_task
        graph_store.close()


async def _run_autonomy_scan(graph_store: GraphStore) -> None:
    try:
        async with SessionLocal() as db:
            users = (
                await db.scalars(
                    select(User).where(User.status == "active")
                )
            ).all()
            for user in users:
                graph = GraphService(graph_store, db, user)
                nodes = await graph.list_nodes(limit=300)
                await TopicService(graph).backfill_changed_nodes(nodes)
                for node in nodes:
                    await AutonomyService(db, user).activate_node(
                        graph,
                        node,
                        queue_growth=True,
                    )
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.exception("autonomous graph scan failed")
