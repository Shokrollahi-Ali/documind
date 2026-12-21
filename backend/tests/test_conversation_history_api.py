from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from documind.api.conversations import router
from documind.api.dependencies import get_current_user
from documind.db.session import get_database_session
from documind.models.user import User
from documind.schemas.conversation import ConversationDetailResponse


def history_client(current_user: User) -> TestClient:
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: current_user
    app.dependency_overrides[get_database_session] = lambda: AsyncMock(spec=AsyncSession)
    return TestClient(app)


def test_empty_history_is_available_without_creating_a_chat(current_user: User) -> None:
    document_id = uuid4()
    history = ConversationDetailResponse(
        document_id=document_id,
        messages=[],
        has_more=False,
        next_before_position=None,
    )
    with (
        history_client(current_user) as client,
        patch("documind.api.conversations.load_conversation", return_value=history) as load,
    ):
        response = client.get(f"/documents/{document_id}/history?limit=20&before_position=5")
    assert response.status_code == 200
    assert response.json() == history.model_dump(mode="json")
    assert load.call_args.kwargs["owner_id"] == current_user.id
    assert load.call_args.kwargs["document_id"] == document_id
    assert load.call_args.kwargs["limit"] == 20
    assert load.call_args.kwargs["before_position"] == 5


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "before_position=0"])
def test_invalid_pagination_is_rejected(current_user: User, query: str) -> None:
    with (
        history_client(current_user) as client,
        patch("documind.api.conversations.load_conversation") as load,
    ):
        response = client.get(f"/documents/{uuid4()}/history?{query}")
    assert response.status_code == 422
    load.assert_not_awaited()


@pytest.mark.parametrize("unavailable", [False, True])
def test_history_errors_are_safe(current_user: User, unavailable: bool) -> None:
    with (
        history_client(current_user) as client,
        patch("documind.api.conversations.load_conversation", return_value=None) as load,
    ):
        if unavailable:
            load.side_effect = SQLAlchemyError("private")
        response = client.get(f"/documents/{uuid4()}/history")
    assert response.status_code == (503 if unavailable else 404)
    assert "private" not in response.text


def test_history_requires_authentication() -> None:
    app = FastAPI()
    app.include_router(router)
    app.state.settings = MagicMock(session_cookie_name="documind_session")
    app.dependency_overrides[get_database_session] = lambda: AsyncMock(spec=AsyncSession)
    with TestClient(app) as client, patch("documind.api.conversations.load_conversation") as load:
        response = client.get(f"/documents/{uuid4()}/history")
    assert response.status_code == 401
    load.assert_not_awaited()
