from collections import defaultdict
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from documind.documents.service import get_document
from documind.models.conversation_citation import ConversationCitation
from documind.models.conversation_message import ConversationMessage
from documind.schemas.conversation import (
    ConversationCitationResponse,
    ConversationDetailResponse,
    ConversationMessageResponse,
)


async def load_conversation(
    database_session: AsyncSession,
    document_id: UUID,
    owner_id: UUID,
    limit: int,
    before_position: int | None = None,
) -> ConversationDetailResponse | None:
    if limit <= 0:
        raise ValueError("Message limit must be positive")

    document = await get_document(
        database_session=database_session,
        document_id=document_id,
        owner_id=owner_id,
    )
    if document is None:
        return None

    message_statement = select(ConversationMessage).where(
        ConversationMessage.document_id == document_id
    )
    if before_position is not None:
        message_statement = message_statement.where(ConversationMessage.position < before_position)

    message_statement = message_statement.order_by(ConversationMessage.position.desc()).limit(
        limit + 1
    )
    message_result = await database_session.execute(message_statement)
    newest_messages = list(message_result.scalars().all())
    has_more = len(newest_messages) > limit
    messages = list(reversed(newest_messages[:limit]))

    citations_by_message_id: dict[UUID, list[ConversationCitation]] = defaultdict(list)
    if messages:
        message_ids = [message.id for message in messages]
        citation_statement = (
            select(ConversationCitation)
            .where(ConversationCitation.message_id.in_(message_ids))
            .order_by(ConversationCitation.message_id, ConversationCitation.position)
        )
        citation_result = await database_session.execute(citation_statement)
        for citation in citation_result.scalars():
            citations_by_message_id[citation.message_id].append(citation)

    response_messages = [
        ConversationMessageResponse(
            id=message.id,
            position=message.position,
            role=message.role,
            content=message.content,
            created_at=message.created_at,
            citations=[
                ConversationCitationResponse(
                    chunk_index=citation.chunk_index,
                    page_number=citation.page_number,
                    text=citation.text,
                )
                for citation in citations_by_message_id[message.id]
            ],
        )
        for message in messages
    ]

    return ConversationDetailResponse(
        document_id=document_id,
        messages=response_messages,
        has_more=has_more,
        next_before_position=messages[0].position if has_more else None,
    )
