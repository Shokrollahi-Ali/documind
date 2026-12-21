import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from documind.api.dependencies import get_current_user
from documind.api.routes import DOCUMENT_HISTORY
from documind.conversations.history import load_conversation
from documind.db.session import get_database_session
from documind.models.user import User
from documind.schemas.conversation import ConversationDetailResponse

logger = logging.getLogger(__name__)

router = APIRouter(tags=["documents"])


@router.get(DOCUMENT_HISTORY, response_model=ConversationDetailResponse)
async def retrieve_document_history(
    document_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    database_session: Annotated[AsyncSession, Depends(get_database_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    before_position: Annotated[int | None, Query(ge=1)] = None,
) -> ConversationDetailResponse:
    try:
        history = await load_conversation(
            database_session=database_session,
            document_id=document_id,
            owner_id=user.id,
            limit=limit,
            before_position=before_position,
        )
    except SQLAlchemyError as error:
        logger.error("Conversation retrieval failed: %s", type(error).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Conversation history is temporarily unavailable",
        ) from error

    if history is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    return history
