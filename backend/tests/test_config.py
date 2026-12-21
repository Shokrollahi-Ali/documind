import pytest
from pydantic import ValidationError

from documind.core.config import Settings

PRODUCTION_DATABASE_URL = "postgresql+psycopg://documind:production-secret@db.internal/documind"
PRODUCTION_RATE_LIMIT_STORAGE_URL = "redis://cache.internal:6379/1"
PRODUCTION_OPENAI_API_KEY = "test-openai-key"
PRODUCTION_ANSWER_MODEL = "test-answer-model"


@pytest.mark.parametrize("timeout", [0, -1])
def test_rejects_non_positive_embedding_timeout(timeout: float) -> None:
    with pytest.raises(ValidationError, match="embedding_request_timeout_seconds"):
        Settings(_env_file=None, embedding_request_timeout_seconds=timeout)


def test_reads_embedding_configuration_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DOCUMIND_OPENAI_API_KEY", "test-embedding-key")
    monkeypatch.setenv("DOCUMIND_EMBEDDING_REQUEST_TIMEOUT_SECONDS", "12.5")
    monkeypatch.setenv("DOCUMIND_EMBEDDING_MODEL", "text-embedding-3-small")

    settings = Settings(_env_file=None)

    assert settings.openai_api_key is not None
    assert settings.openai_api_key.get_secret_value() == "test-embedding-key"
    assert "test-embedding-key" not in repr(settings)
    assert settings.embedding_request_timeout_seconds == 12.5
    assert settings.embedding_model == "text-embedding-3-small"


def test_rejects_embedding_model_incompatible_with_storage() -> None:
    with pytest.raises(ValidationError, match="embedding_model"):
        Settings(_env_file=None, embedding_model="text-embedding-3-large")


@pytest.fixture(autouse=True)
def clear_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DOCUMIND_DATABASE_URL", raising=False)


def test_rejects_default_database_url_in_production() -> None:
    with pytest.raises(ValidationError, match="DOCUMIND_DATABASE_URL must be set"):
        Settings(_env_file=None, environment="production")


def test_rejects_local_database_password_in_production() -> None:
    with pytest.raises(ValidationError, match="DOCUMIND_DATABASE_URL must be set"):
        Settings(
            _env_file=None,
            environment="production",
            database_url="postgresql+psycopg://documind:documind-local-only@db.internal/documind",
        )


def test_accepts_explicit_database_url_in_production() -> None:
    settings = Settings(
        _env_file=None,
        environment="production",
        database_url=PRODUCTION_DATABASE_URL,
        rate_limit_storage_url=PRODUCTION_RATE_LIMIT_STORAGE_URL,
        openai_api_key=PRODUCTION_OPENAI_API_KEY,
        answer_model=PRODUCTION_ANSWER_MODEL,
    )

    assert settings.database_url.get_secret_value() == PRODUCTION_DATABASE_URL


@pytest.mark.parametrize("environment", ["development", "test"])
def test_allows_default_database_url_outside_production(environment: str) -> None:
    settings = Settings(_env_file=None, environment=environment)

    assert "documind-local-only" in settings.database_url.get_secret_value()


@pytest.mark.parametrize("session_lifetime_seconds", [0, -1])
def test_rejects_non_positive_session_lifetime(session_lifetime_seconds: int) -> None:
    with pytest.raises(ValidationError, match="session_lifetime_seconds"):
        Settings(
            _env_file=None,
            session_lifetime_seconds=session_lifetime_seconds,
        )


def test_reads_session_lifetime_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DOCUMIND_SESSION_LIFETIME_SECONDS", "3600")

    settings = Settings(_env_file=None)

    assert settings.session_lifetime_seconds == 3600


def test_reads_session_cookie_name_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DOCUMIND_SESSION_COOKIE_NAME", "custom_session")

    settings = Settings(_env_file=None)

    assert settings.session_cookie_name == "custom_session"


def test_rejects_empty_session_cookie_name() -> None:
    with pytest.raises(ValidationError, match="session_cookie_name"):
        Settings(_env_file=None, session_cookie_name="")


def test_reads_celery_broker_url_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    broker_url = "redis://localhost:6379/0"
    monkeypatch.setenv("DOCUMIND_CELERY_BROKER_URL", broker_url)

    settings = Settings(_env_file=None)

    assert settings.celery_broker_url is not None
    assert settings.celery_broker_url.get_secret_value() == broker_url


@pytest.mark.parametrize("lease_seconds", [0, -1])
def test_rejects_non_positive_processing_lease(lease_seconds: int) -> None:
    with pytest.raises(ValidationError, match="processing_lease_seconds"):
        Settings(_env_file=None, processing_lease_seconds=lease_seconds)


def test_reads_processing_lease_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DOCUMIND_PROCESSING_LEASE_SECONDS", "600")

    settings = Settings(_env_file=None)

    assert settings.processing_lease_seconds == 600


@pytest.mark.parametrize("interval", [0, -1])
def test_rejects_non_positive_dispatch_interval(interval: float) -> None:
    with pytest.raises(ValidationError, match="processing_dispatch_interval_seconds"):
        Settings(_env_file=None, processing_dispatch_interval_seconds=interval)


def test_reads_dispatch_interval_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DOCUMIND_PROCESSING_DISPATCH_INTERVAL_SECONDS", "2.5")
    assert Settings(_env_file=None).processing_dispatch_interval_seconds == 2.5


@pytest.mark.parametrize("turns", [0, -1, 51])
def test_rejects_invalid_conversation_history_limit(turns: int) -> None:
    with pytest.raises(ValidationError, match="conversation_history_max_turns"):
        Settings(_env_file=None, conversation_history_max_turns=turns)


def test_reads_conversation_history_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DOCUMIND_CONVERSATION_HISTORY_MAX_TURNS", "3")
    assert Settings(_env_file=None).conversation_history_max_turns == 3


def test_rejects_in_memory_rate_limits_in_production() -> None:
    with pytest.raises(ValidationError, match="DOCUMIND_RATE_LIMIT_STORAGE_URL must be set"):
        Settings(_env_file=None, environment="production", database_url=PRODUCTION_DATABASE_URL)


@pytest.mark.parametrize("environment", ["development", "test"])
def test_allows_in_memory_rate_limits_outside_production(environment: str) -> None:
    settings = Settings(_env_file=None, environment=environment)

    assert settings.rate_limit_storage_url.get_secret_value() == "memory://"


def test_reads_rate_limits_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DOCUMIND_QUESTION_RATE_LIMIT", "5/minute;100/day")
    monkeypatch.setenv("DOCUMIND_UPLOAD_RATE_LIMIT", "3/hour")
    monkeypatch.setenv("DOCUMIND_LOGIN_RATE_LIMIT", "10/minute")

    settings = Settings(_env_file=None)

    assert settings.question_rate_limit == "5/minute;100/day"
    assert settings.upload_rate_limit == "3/hour"
    assert settings.login_rate_limit == "10/minute"


@pytest.mark.parametrize(
    "field_name",
    ["question_rate_limit", "upload_rate_limit", "login_rate_limit"],
)
def test_rejects_invalid_rate_limit(field_name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(f"DOCUMIND_{field_name.upper()}", "ten per minute")

    with pytest.raises(ValidationError, match=field_name):
        Settings(_env_file=None)


@pytest.mark.parametrize(
    ("variable_name", "value", "message"),
    [
        ("DOCUMIND_S3_ENDPOINT_URL", "http://localstack:4566", "DOCUMIND_S3_ENDPOINT_URL must not"),
        ("DOCUMIND_S3_ACCESS_KEY_ID", "test-key", "use the container's IAM role"),
        ("DOCUMIND_S3_SECRET_ACCESS_KEY", "test-secret", "use the container's IAM role"),
    ],
)
def test_rejects_local_storage_settings_in_production(
    monkeypatch: pytest.MonkeyPatch,
    variable_name: str,
    value: str,
    message: str,
) -> None:
    monkeypatch.setenv(variable_name, value)

    with pytest.raises(ValidationError, match=message):
        Settings(
            _env_file=None,
            environment="production",
            database_url=PRODUCTION_DATABASE_URL,
            rate_limit_storage_url=PRODUCTION_RATE_LIMIT_STORAGE_URL,
        )


def test_allows_local_storage_settings_outside_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DOCUMIND_S3_ENDPOINT_URL", "http://localstack:4566")
    monkeypatch.setenv("DOCUMIND_S3_ACCESS_KEY_ID", "test-key")
    monkeypatch.setenv("DOCUMIND_S3_SECRET_ACCESS_KEY", "test-secret")

    settings = Settings(_env_file=None, environment="development")

    assert str(settings.s3_endpoint_url) == "http://localstack:4566/"


@pytest.mark.parametrize(
    ("openai_api_key", "answer_model", "message"),
    [
        (None, PRODUCTION_ANSWER_MODEL, "DOCUMIND_OPENAI_API_KEY must be set"),
        ("   ", PRODUCTION_ANSWER_MODEL, "DOCUMIND_OPENAI_API_KEY must be set"),
        (PRODUCTION_OPENAI_API_KEY, None, "DOCUMIND_ANSWER_MODEL must be set"),
    ],
)
def test_requires_answer_configuration_in_production(
    openai_api_key: str | None,
    answer_model: str | None,
    message: str,
) -> None:
    with pytest.raises(ValidationError, match=message):
        Settings(
            _env_file=None,
            environment="production",
            database_url=PRODUCTION_DATABASE_URL,
            rate_limit_storage_url=PRODUCTION_RATE_LIMIT_STORAGE_URL,
            openai_api_key=openai_api_key,
            answer_model=answer_model,
        )
