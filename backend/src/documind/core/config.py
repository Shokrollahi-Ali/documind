from typing import Literal, Self

from limits import parse_many
from pydantic import AnyHttpUrl, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LOCAL_DATABASE_PASSWORD = "documind-local-only"
IN_MEMORY_RATE_LIMIT_STORAGE = "memory://"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DOCUMIND_",
        env_file=".env",
        extra="ignore",
    )

    environment: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    database_url: SecretStr = SecretStr(
        f"postgresql+psycopg://documind:{LOCAL_DATABASE_PASSWORD}@localhost:5432/documind"
    )
    celery_broker_url: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    embedding_model: Literal["text-embedding-3-small"] = "text-embedding-3-small"
    embedding_request_timeout_seconds: float = Field(default=30.0, gt=0)
    answer_model: str | None = Field(default=None, min_length=1)
    answer_request_timeout_seconds: float = Field(default=30.0, gt=0)
    answer_max_output_tokens: int = Field(default=2000, gt=0)
    processing_dispatch_interval_seconds: float = Field(default=5.0, gt=0)
    processing_lease_seconds: int = Field(default=300, gt=0)
    chunk_size_chars: int = Field(default=1000, gt=0)
    chunk_overlap_chars: int = Field(default=200, ge=0)
    conversation_history_max_turns: int = Field(default=10, ge=1, le=50)
    retrieval_top_k: int = Field(default=5, ge=1, le=20)
    max_upload_size_bytes: int = Field(default=20 * 1024 * 1024, gt=0)
    session_lifetime_seconds: int = Field(default=24 * 60 * 60, gt=0)
    session_cookie_name: str = Field(default="documind_session", min_length=1)
    s3_bucket: str = Field(default="documind-documents", min_length=1)
    s3_region: str = Field(default="us-east-1", min_length=1)
    s3_endpoint_url: AnyHttpUrl | None = None
    s3_access_key_id: SecretStr | None = None
    s3_secret_access_key: SecretStr | None = None
    rate_limit_storage_url: SecretStr = SecretStr(IN_MEMORY_RATE_LIMIT_STORAGE)
    question_rate_limit: str = "10/minute;200/day"
    upload_rate_limit: str = "20/hour"
    login_rate_limit: str = "5/minute"

    @field_validator("question_rate_limit", "upload_rate_limit", "login_rate_limit")
    @classmethod
    def validate_rate_limit(cls, value: str) -> str:
        parse_many(value)
        return value

    @model_validator(mode="after")
    def reject_local_database_in_production(self) -> Self:
        if (
            self.environment == "production"
            and LOCAL_DATABASE_PASSWORD in self.database_url.get_secret_value()
        ):
            raise ValueError(
                "DOCUMIND_DATABASE_URL must be set to a production database "
                "when DOCUMIND_ENVIRONMENT is production"
            )
        return self

    @model_validator(mode="after")
    def reject_in_memory_rate_limits_in_production(self) -> Self:
        if (
            self.environment == "production"
            and self.rate_limit_storage_url.get_secret_value() == IN_MEMORY_RATE_LIMIT_STORAGE
        ):
            raise ValueError(
                "DOCUMIND_RATE_LIMIT_STORAGE_URL must be set to a shared Redis "
                "when DOCUMIND_ENVIRONMENT is production"
            )
        return self

    @model_validator(mode="after")
    def reject_local_storage_settings_in_production(self) -> Self:
        if self.environment != "production":
            return self

        if self.s3_endpoint_url is not None:
            raise ValueError(
                "DOCUMIND_S3_ENDPOINT_URL must not be set when DOCUMIND_ENVIRONMENT is production"
            )

        if self.s3_access_key_id is not None or self.s3_secret_access_key is not None:
            raise ValueError(
                "DOCUMIND_S3_ACCESS_KEY_ID and DOCUMIND_S3_SECRET_ACCESS_KEY must not be set "
                "when DOCUMIND_ENVIRONMENT is production; use the container's IAM role"
            )
        return self

    @model_validator(mode="after")
    def require_answer_configuration_in_production(self) -> Self:
        if self.environment != "production":
            return self

        if self.openai_api_key is None or not self.openai_api_key.get_secret_value().strip():
            raise ValueError(
                "DOCUMIND_OPENAI_API_KEY must be set when DOCUMIND_ENVIRONMENT is production"
            )

        if self.answer_model is None:
            raise ValueError(
                "DOCUMIND_ANSWER_MODEL must be set when DOCUMIND_ENVIRONMENT is production"
            )
        return self

    @model_validator(mode="after")
    def validate_chunk_overlap(self) -> Self:
        if self.chunk_overlap_chars >= self.chunk_size_chars:
            raise ValueError("Chunk overlap must be smaller than chunk size")
        return self
