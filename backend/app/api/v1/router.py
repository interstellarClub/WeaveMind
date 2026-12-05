from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.commitments import router as commitments_router
from app.api.v1.data import router as data_router
from app.api.v1.events import router as events_router
from app.api.v1.governance import router as governance_router
from app.api.v1.graph import router as graph_router
from app.api.v1.growth import router as growth_router
from app.api.v1.integrations import router as integrations_router
from app.api.v1.materials import router as materials_router
from app.api.v1.models import router as models_router
from app.api.v1.nodes import router as nodes_router
from app.api.v1.quality import router as quality_router
from app.api.v1.relations import router as relations_router
from app.api.v1.reports import router as reports_router
from app.api.v1.sources import router as sources_router
from app.api.v1.tasks import router as tasks_router
from app.api.v1.topics import router as topics_router

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(events_router)
api_router.include_router(graph_router)
api_router.include_router(nodes_router)
api_router.include_router(relations_router)
api_router.include_router(governance_router)
api_router.include_router(sources_router)
api_router.include_router(tasks_router)
api_router.include_router(integrations_router)
api_router.include_router(reports_router)
api_router.include_router(commitments_router)
api_router.include_router(data_router)
api_router.include_router(topics_router)
api_router.include_router(growth_router)
api_router.include_router(quality_router)
api_router.include_router(models_router)
api_router.include_router(materials_router)
