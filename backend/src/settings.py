import re
from functools import cached_property
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import AnyHttpUrl, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

ORIGIN_PATTERN = re.compile(r"^https?://[^/\s?#]+$")

# Годится только для локальной разработки: вне development использование этого значения запрещено.
DEV_DEFAULT_JWT_SECRET = "insecure-development-secret-key-change-me-please"
JWT_SECRET_MIN_LENGTH = 32


def _validate_s3_url(value: str, env_name: str) -> str:
    cleaned = value.strip().rstrip("/")
    if not cleaned:
        return ""
    parsed = urlsplit(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(f"{env_name} должен быть корректным HTTP(S) URL")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError(f"{env_name} не должен содержать учётные данные, query или fragment")
    return cleaned


class Settings(BaseSettings):
    environment: str = Field(default="development", alias="ENVIRONMENT")
    debug: bool = Field(default=True, alias="DEBUG")
    app_title: str = Field(default="FastAPI Template", alias="APP_TITLE")

    sentry_enabled: bool = Field(default=False, alias="SENTRY_ENABLED")
    sentry_dsn: str = Field(default="", alias="SENTRY_DSN")
    sentry_environment: str = Field(default="development", alias="SENTRY_ENVIRONMENT")
    sentry_traces_sample_rate: float = Field(default=0.0, alias="SENTRY_TRACES_SAMPLE_RATE", ge=0.0, le=1.0)
    sentry_release: str | None = Field(default=None, alias="SENTRY_RELEASE")

    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=list, alias="CORS_ORIGINS")

    postgres_user: str = Field(default="app", alias="POSTGRES_USER")
    postgres_password: str = Field(default="app", alias="POSTGRES_PASSWORD")
    postgres_host: str = Field(default="localhost", alias="POSTGRES_HOST")
    postgres_port: int = Field(default=5432, alias="POSTGRES_PORT")
    postgres_db: str = Field(default="app", alias="POSTGRES_DB")

    jwt_secret: str = Field(default=DEV_DEFAULT_JWT_SECRET, alias="JWT_SECRET")
    access_token_ttl_minutes: int = Field(default=15, alias="ACCESS_TOKEN_TTL_MINUTES", gt=0)
    refresh_token_ttl_days: int = Field(default=30, alias="REFRESH_TOKEN_TTL_DAYS", gt=0)
    cookie_secure: bool | None = Field(default=None, alias="COOKIE_SECURE")
    cookie_domain: str | None = Field(default=None, alias="COOKIE_DOMAIN")
    cookie_samesite: Literal["lax", "strict", "none"] = Field(default="lax", alias="COOKIE_SAMESITE")
    registration_enabled: bool = Field(default=False, alias="REGISTRATION_ENABLED")
    seeding_enabled: bool = Field(default=True, alias="SEEDING_ENABLED")

    s3_endpoint_url: str = Field(default="", alias="S3_ENDPOINT_URL")
    s3_region: str = Field(default="us-east-1", alias="S3_REGION")
    s3_bucket: str = Field(default="", alias="S3_BUCKET")
    s3_access_key_id: SecretStr = Field(default=SecretStr(""), alias="S3_ACCESS_KEY_ID")
    s3_secret_access_key: SecretStr = Field(default=SecretStr(""), alias="S3_SECRET_ACCESS_KEY")
    s3_public_base_url: str = Field(default="", alias="S3_PUBLIC_BASE_URL")
    s3_key_prefix: str = Field(default="", alias="S3_KEY_PREFIX")
    s3_addressing_style: Literal["path", "virtual", "auto"] = Field(default="path", alias="S3_ADDRESSING_STYLE")
    file_max_bytes: int = Field(default=10_485_760, alias="FILE_MAX_BYTES", gt=0)

    ai_expense_api_key: SecretStr = Field(default=SecretStr(""), alias="AI_EXPENSE_API_KEY")
    ai_expense_base_url: AnyHttpUrl = Field(
        default=AnyHttpUrl("https://openrouter.ai/api/v1"), alias="AI_EXPENSE_BASE_URL"
    )
    ai_expense_model: str = Field(default="google/gemini-3.1-flash-lite", alias="AI_EXPENSE_MODEL", min_length=1)
    ai_expense_temperature: float | None = Field(default=None, alias="AI_EXPENSE_TEMPERATURE", ge=0, le=2)
    ai_expense_max_output_tokens: int = Field(default=8192, alias="AI_EXPENSE_MAX_OUTPUT_TOKENS", gt=0)
    ai_expense_max_response_bytes: int = Field(default=1048576, alias="AI_EXPENSE_MAX_RESPONSE_BYTES", gt=0)
    ai_expense_provider_image_bytes: int = Field(
        default=4 * 1024 * 1024, alias="AI_EXPENSE_PROVIDER_IMAGE_BYTES", ge=100000, le=10_000_000
    )
    ai_expense_timeout: float = Field(default=120, alias="AI_EXPENSE_TIMEOUT", gt=0)
    ai_expense_queue_ttl_seconds: int = Field(default=86_400, alias="AI_EXPENSE_QUEUE_TTL_SECONDS", gt=0)
    ai_expense_dispatch_interval: float = Field(default=1, alias="AI_EXPENSE_DISPATCH_INTERVAL", gt=0)
    ai_expense_publish_retry_seconds: int = Field(default=5, alias="AI_EXPENSE_PUBLISH_RETRY_SECONDS", gt=0)
    ai_expense_republish_seconds: int = Field(default=300, alias="AI_EXPENSE_REPUBLISH_SECONDS", gt=0)
    celery_broker_url: SecretStr = Field(default=SecretStr("redis://redis:6379/0"), alias="CELERY_BROKER_URL")
    celery_task_soft_time_limit: int = Field(default=380, alias="CELERY_TASK_SOFT_TIME_LIMIT", gt=0)
    celery_task_time_limit: int = Field(default=400, alias="CELERY_TASK_TIME_LIMIT", gt=0)
    celery_visibility_timeout: int = Field(default=600, alias="CELERY_VISIBILITY_TIMEOUT", gt=0)
    ai_expense_max_image_bytes: int = Field(
        default=10_000_000, alias="AI_EXPENSE_MAX_IMAGE_BYTES", gt=0, le=10_000_000
    )
    ai_expense_max_body_bytes: int = Field(default=40 * 1024 * 1024, alias="AI_EXPENSE_MAX_BODY_BYTES", gt=0)
    ai_expense_max_image_pixels: int = Field(default=64_000_000, alias="AI_EXPENSE_MAX_IMAGE_PIXELS", gt=0)

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @model_validator(mode="after")
    def validate_celery_time_limits(self) -> Settings:
        if not self.ai_expense_timeout * 3 < self.celery_task_soft_time_limit < self.celery_task_time_limit:
            raise ValueError("Дедлайн ИИ, мягкий и жёсткий лимиты Celery должны возрастать")
        if self.celery_visibility_timeout <= self.celery_task_time_limit:
            raise ValueError("Период невидимости задания должен превышать жёсткий лимит Celery")
        return self

    @field_validator("ai_expense_temperature", mode="before")
    @classmethod
    def parse_ai_expense_temperature(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("ai_expense_base_url")
    @classmethod
    def validate_ai_expense_base_url(cls, value: AnyHttpUrl) -> AnyHttpUrl:
        if value.username or value.password or value.query or value.fragment:
            raise ValueError("AI_EXPENSE_BASE_URL должен содержать только адрес и путь API")
        return value

    @field_validator("s3_addressing_style", mode="before")
    @classmethod
    def normalize_s3_addressing_style(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("s3_key_prefix")
    @classmethod
    def validate_s3_key_prefix(cls, value: str) -> str:
        cleaned = value.strip().strip("/")
        if not cleaned:
            return ""
        if "\\" in cleaned or any(ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
            raise ValueError("S3_KEY_PREFIX содержит недопустимые символы")
        segments = cleaned.split("/")
        if any(not segment or segment in {".", ".."} for segment in segments):
            raise ValueError("S3_KEY_PREFIX содержит недопустимые сегменты пути")
        return cleaned

    @model_validator(mode="after")
    def validate_s3_settings(self) -> Settings:
        self.s3_endpoint_url = _validate_s3_url(self.s3_endpoint_url, "S3_ENDPOINT_URL")
        self.s3_public_base_url = _validate_s3_url(self.s3_public_base_url, "S3_PUBLIC_BASE_URL")
        self.s3_bucket = self.s3_bucket.strip()
        self.s3_region = self.s3_region.strip() or "us-east-1"

        required = {
            "S3_ENDPOINT_URL": self.s3_endpoint_url,
            "S3_BUCKET": self.s3_bucket,
            "S3_ACCESS_KEY_ID": self.s3_access_key_id.get_secret_value().strip(),
            "S3_SECRET_ACCESS_KEY": self.s3_secret_access_key.get_secret_value().strip(),
            "S3_PUBLIC_BASE_URL": self.s3_public_base_url,
        }
        filled = [name for name, val in required.items() if val]
        if filled and len(filled) != len(required):
            missing = ", ".join(name for name, val in required.items() if not val)
            raise ValueError(f"Настройки S3 заполнены частично, не хватает: {missing}")
        return self

    @field_validator("cookie_samesite", mode="before")
    @classmethod
    def normalize_cookie_samesite(cls, value: object) -> object:
        return value.lower() if isinstance(value, str) else value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_cors_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, value: list[str]) -> list[str]:
        for origin in value:
            if not ORIGIN_PATTERN.fullmatch(origin):
                raise ValueError(f"CORS_ORIGINS: некорректный origin {origin!r}, ожидается scheme://host[:port]")
        return value

    @model_validator(mode="after")
    def validate_production_secrets(self) -> Settings:
        if self.sentry_enabled and not self.sentry_dsn:
            raise ValueError("SENTRY_DSN is required when SENTRY_ENABLED=true")
        return self

    @model_validator(mode="after")
    def validate_jwt_secret(self) -> Settings:
        if self.environment != "development":
            if self.jwt_secret == DEV_DEFAULT_JWT_SECRET:
                raise ValueError("JWT_SECRET must be set outside development")
            if len(self.jwt_secret) < JWT_SECRET_MIN_LENGTH:
                raise ValueError(f"JWT_SECRET must be at least {JWT_SECRET_MIN_LENGTH} characters outside development")
        return self

    @model_validator(mode="after")
    def validate_cookie_samesite(self) -> Settings:
        if self.cookie_samesite == "none" and not self.cookie_secure_resolved:
            raise ValueError("COOKIE_SAMESITE=none requires COOKIE_SECURE=true")
        return self

    @property
    def s3_configured(self) -> bool:
        return all(
            (
                self.s3_endpoint_url,
                self.s3_bucket,
                self.s3_access_key_id.get_secret_value().strip(),
                self.s3_secret_access_key.get_secret_value().strip(),
                self.s3_public_base_url,
            )
        )

    @cached_property
    def cookie_secure_resolved(self) -> bool:
        return self.cookie_secure if self.cookie_secure is not None else self.environment != "development"

    @cached_property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


settings = Settings()
