import pytest
from pydantic import ValidationError

from settings import AI_EXPENSE_PRESIGNED_URL_TTL_SECONDS, DEV_DEFAULT_JWT_SECRET, Settings


def _settings(monkeypatch: pytest.MonkeyPatch, **env: str | None) -> Settings:
    for key, value in env.items():
        if value is None:
            monkeypatch.delenv(key, raising=False)
        else:
            monkeypatch.setenv(key, value)
    return Settings(_env_file=None)  # type: ignore[call-arg]


def test_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(monkeypatch, ENVIRONMENT="development", REGISTRATION_ENABLED=None)

    assert settings.jwt_secret == DEV_DEFAULT_JWT_SECRET
    assert settings.access_token_ttl_minutes == 15
    assert settings.refresh_token_ttl_days == 30
    assert settings.cookie_samesite == "lax"
    assert settings.registration_enabled is False
    assert settings.cookie_secure_resolved is False


def test_cookie_secure_resolved_defaults_true_outside_development(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(monkeypatch, ENVIRONMENT="production", JWT_SECRET="x" * 32)

    assert settings.cookie_secure_resolved is True


def test_cookie_secure_explicit_overrides_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(monkeypatch, ENVIRONMENT="production", JWT_SECRET="x" * 32, COOKIE_SECURE="false")

    assert settings.cookie_secure_resolved is False


@pytest.mark.parametrize("value", ["Lax", "STRICT", "None"])
def test_cookie_samesite_is_normalized(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    kwargs = {"ENVIRONMENT": "development", "COOKIE_SAMESITE": value}
    if value.lower() == "none":
        kwargs["COOKIE_SECURE"] = "true"
    settings = _settings(monkeypatch, **kwargs)

    assert settings.cookie_samesite == value.lower()


def test_default_secret_rejected_outside_development(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        _settings(monkeypatch, ENVIRONMENT="production")


def test_short_secret_rejected_outside_development(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        _settings(monkeypatch, ENVIRONMENT="production", JWT_SECRET="x" * 31)


def test_long_secret_accepted_outside_development(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(monkeypatch, ENVIRONMENT="production", JWT_SECRET="x" * 32)

    assert settings.jwt_secret == "x" * 32


def test_samesite_none_requires_secure(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError, match="COOKIE_SAMESITE"):
        _settings(
            monkeypatch,
            ENVIRONMENT="development",
            COOKIE_SAMESITE="none",
            COOKIE_SECURE="false",
        )


def test_samesite_none_with_secure_is_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(
        monkeypatch,
        ENVIRONMENT="development",
        COOKIE_SAMESITE="none",
        COOKIE_SECURE="true",
    )

    assert settings.cookie_samesite == "none"


@pytest.mark.parametrize("value", ["0", "-1"])
def test_non_positive_ttl_rejected(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    with pytest.raises(ValidationError):
        _settings(monkeypatch, ENVIRONMENT="development", ACCESS_TOKEN_TTL_MINUTES=value)


def test_multiple_origins(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(monkeypatch, CORS_ORIGINS="http://localhost:5173, https://app.example.com")

    assert settings.cors_origins == ["http://localhost:5173", "https://app.example.com"]


@pytest.mark.parametrize("value", [None, ""])
def test_empty_or_missing_means_no_origins(monkeypatch: pytest.MonkeyPatch, value: str | None) -> None:
    assert _settings(monkeypatch, CORS_ORIGINS=value).cors_origins == []


@pytest.mark.parametrize(
    "value",
    ["*", "app.example.com", "https://app.example.com/path", "https://app.example.com/", "ftp://app.example.com"],
)
def test_invalid_origins_are_rejected(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    with pytest.raises(ValidationError):
        _settings(monkeypatch, CORS_ORIGINS=value)


S3_ENV_KEYS = (
    "S3_ENDPOINT_URL",
    "S3_REGION",
    "S3_BUCKET",
    "S3_ACCESS_KEY_ID",
    "S3_SECRET_ACCESS_KEY",
    "S3_PUBLIC_BASE_URL",
    "S3_KEY_PREFIX",
    "S3_ADDRESSING_STYLE",
    "FILE_MAX_BYTES",
)


def _s3_settings(monkeypatch: pytest.MonkeyPatch, **overrides: str | None) -> Settings:
    for key in S3_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    for key, value in overrides.items():
        if value is None:
            monkeypatch.delenv(key, raising=False)
        else:
            monkeypatch.setenv(key, value)
    return Settings(_env_file=None)  # type: ignore[call-arg]


def test_empty_s3_settings_disable_storage_cleanly(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = _s3_settings(monkeypatch)
    assert cfg.s3_configured is False
    assert cfg.file_max_bytes == 10_485_760
    assert cfg.s3_addressing_style == "path"


def test_complete_minio_and_selectel_settings_enable_storage(monkeypatch: pytest.MonkeyPatch) -> None:
    minio = _s3_settings(
        monkeypatch,
        S3_ENDPOINT_URL="http://minio:9000/",
        S3_REGION="us-east-1",
        S3_BUCKET=" moneyhelper ",
        S3_ACCESS_KEY_ID="minioadmin",
        S3_SECRET_ACCESS_KEY="minioadmin",
        S3_PUBLIC_BASE_URL="http://localhost:9000/moneyhelper/",
        S3_KEY_PREFIX="/uploads/prod/",
    )
    assert minio.s3_configured is True
    assert minio.s3_endpoint_url == "http://minio:9000"
    assert minio.s3_public_base_url == "http://localhost:9000/moneyhelper"
    assert minio.s3_bucket == "moneyhelper"
    assert minio.s3_key_prefix == "uploads/prod"

    selectel = _s3_settings(
        monkeypatch,
        S3_ENDPOINT_URL="https://s3.ru-1.storage.selcloud.ru",
        S3_REGION="ru-1",
        S3_BUCKET="mh-files",
        S3_ACCESS_KEY_ID="key",
        S3_SECRET_ACCESS_KEY="secret",
        S3_PUBLIC_BASE_URL="https://files.example.com",
        S3_ADDRESSING_STYLE="virtual",
    )
    assert selectel.s3_configured is True
    assert selectel.s3_addressing_style == "virtual"


def test_partial_s3_settings_fail_fast(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError, match="частично"):
        _s3_settings(monkeypatch, S3_ENDPOINT_URL="http://minio:9000", S3_BUCKET="moneyhelper")


@pytest.mark.parametrize(
    "bad_url",
    [
        "ftp://minio:9000",
        "http://user:pass@minio:9000",
        "https://example.com?foo=bar",
        "https://example.com#frag",
        "not-a-url",
    ],
)
def test_invalid_s3_urls_are_rejected(monkeypatch: pytest.MonkeyPatch, bad_url: str) -> None:
    with pytest.raises(ValidationError):
        _s3_settings(
            monkeypatch,
            S3_ENDPOINT_URL=bad_url,
            S3_BUCKET="moneyhelper",
            S3_ACCESS_KEY_ID="key",
            S3_SECRET_ACCESS_KEY="secret",
            S3_PUBLIC_BASE_URL="http://localhost:9000/moneyhelper",
        )


@pytest.mark.parametrize("bad_prefix", ["../escape", "a/../b", "prefix\x07bad"])
def test_unsafe_s3_key_prefix_is_rejected(monkeypatch: pytest.MonkeyPatch, bad_prefix: str) -> None:
    with pytest.raises(ValidationError):
        _s3_settings(monkeypatch, S3_KEY_PREFIX=bad_prefix)


def test_file_max_bytes_must_be_positive(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError):
        _s3_settings(monkeypatch, FILE_MAX_BYTES="0")


def test_enabled_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _settings(monkeypatch, SEEDING_ENABLED=None).seeding_enabled is True


def test_reads_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _settings(monkeypatch, SEEDING_ENABLED="false").seeding_enabled is False


def test_ai_expense_image_mode_defaults_to_inline(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(monkeypatch, ENVIRONMENT="development", AI_EXPENSE_IMAGE_MODE=None)
    assert settings.ai_expense_image_mode == "inline"


@pytest.mark.parametrize("value", ["url", "INLINE", " Url "])
def test_ai_expense_image_mode_accepts_known_values(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    settings = _settings(monkeypatch, ENVIRONMENT="development", AI_EXPENSE_IMAGE_MODE=value)
    assert settings.ai_expense_image_mode == value.strip().lower()


@pytest.mark.parametrize("value", ["public", "s3", ""])
def test_ai_expense_image_mode_rejects_unknown_values(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    with pytest.raises(ValidationError):
        _settings(monkeypatch, ENVIRONMENT="development", AI_EXPENSE_IMAGE_MODE=value)


def test_presigned_url_ttl_covers_ai_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(monkeypatch, ENVIRONMENT="development")
    assert settings.ai_expense_timeout < AI_EXPENSE_PRESIGNED_URL_TTL_SECONDS
    assert settings.ai_expense_timeout == 120
    assert settings.celery_task_soft_time_limit == 380
    assert settings.celery_task_time_limit == 400
    assert settings.celery_visibility_timeout == 600
    assert settings.ai_expense_timeout * 3 < settings.celery_task_soft_time_limit < settings.celery_task_time_limit
    assert settings.celery_visibility_timeout > settings.celery_task_time_limit


def test_ai_timeout_not_below_presigned_ttl_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError, match="предподписанной ссылки"):
        _settings(
            monkeypatch,
            ENVIRONMENT="development",
            AI_EXPENSE_TIMEOUT="300",
            CELERY_TASK_SOFT_TIME_LIMIT="1000",
            CELERY_TASK_TIME_LIMIT="1100",
            CELERY_VISIBILITY_TIMEOUT="1200",
        )
