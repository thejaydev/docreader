from fastapi import APIRouter

from app.api.v1 import (
    admin,
    auth,
    chats,
    documents,
    graph,
    health,
    messages,
    models,
    projects,
    settings,
    stats,
    users,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(admin.router)
api_router.include_router(models.router)
api_router.include_router(projects.router)
api_router.include_router(documents.router)
api_router.include_router(graph.router)
api_router.include_router(chats.router)
api_router.include_router(messages.router)
api_router.include_router(settings.router)
api_router.include_router(stats.router)
