from fastapi import APIRouter

from documind.api.auth import router as auth_router
from documind.api.conversations import router as conversations_router
from documind.api.document_answer import router as document_answer_router
from documind.api.document_search import router as document_search_router
from documind.api.documents import router as documents_router
from documind.api.health import router as health_router
from documind.api.readiness import router as readiness_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(readiness_router)
api_router.include_router(documents_router)
api_router.include_router(document_search_router)
api_router.include_router(document_answer_router)
api_router.include_router(conversations_router)
api_router.include_router(auth_router)
