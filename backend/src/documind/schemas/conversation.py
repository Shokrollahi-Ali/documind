from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from documind.models.conversation_message import MessageRole


class ConversationCitationResponse(BaseModel):
    chunk_index: int
    page_number: int
    text: str


class ConversationMessageResponse(BaseModel):
    id: UUID
    position: int
    role: MessageRole
    content: str
    created_at: datetime
    citations: list[ConversationCitationResponse]


class ConversationDetailResponse(BaseModel):
    document_id: UUID
    messages: list[ConversationMessageResponse]
    has_more: bool
    next_before_position: int | None
