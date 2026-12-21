from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from documind.main import app

pytestmark = pytest.mark.usefixtures("s3_client_factory")


def test_response_includes_a_new_request_id() -> None:
    with TestClient(app) as client:
        response = client.get("/health")

    assert UUID(response.headers["X-Request-ID"]).version == 4


def test_each_request_gets_a_different_id() -> None:
    with TestClient(app) as client:
        first_response = client.get("/health")
        second_response = client.get("/health")

    assert first_response.headers["X-Request-ID"] != second_response.headers["X-Request-ID"]


def test_incoming_request_id_is_reused() -> None:
    incoming_request_id = "7f0c6a3e9b2d4f1a8c5e6d7b8a9f0e1d"

    with TestClient(app) as client:
        response = client.get("/health", headers={"X-Request-ID": incoming_request_id})

    assert response.headers["X-Request-ID"] == incoming_request_id


def test_invalid_incoming_request_id_is_replaced() -> None:
    with TestClient(app) as client:
        response = client.get("/health", headers={"X-Request-ID": "not-a-valid-id"})

    assert UUID(response.headers["X-Request-ID"]).version == 4
