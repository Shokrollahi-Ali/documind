from documind.core.config import Settings
from documind.main import create_app


def test_enables_documentation_in_development() -> None:
    app = create_app(Settings(environment="development"))

    assert app.docs_url == "/docs"
    assert app.openapi_url == "/openapi.json"


def test_disables_documentation_in_production() -> None:
    app = create_app(
        Settings(
            _env_file=None,
            environment="production",
            database_url="postgresql+psycopg://documind:production-secret@db.internal/documind",
            rate_limit_storage_url="redis://cache.internal:6379/1",
            openai_api_key="test-openai-key",
            answer_model="test-answer-model",
        )
    )

    assert app.docs_url is None
    assert app.openapi_url is None
