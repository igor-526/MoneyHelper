import pytest
from pydantic import ValidationError

from settings import Settings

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


def _make_settings(monkeypatch: pytest.MonkeyPatch, **overrides: str | None) -> Settings:
    for key in S3_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    for key, value in overrides.items():
        if value is None:
            monkeypatch.delenv(key, raising=False)
        else:
            monkeypatch.setenv(key, value)
    return Settings(_env_file=None)  # type: ignore[call-arg]


def test_empty_s3_settings_disable_storage_cleanly(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = _make_settings(monkeypatch)
    assert cfg.s3_configured is False
    assert cfg.file_max_bytes == 10_485_760
    assert cfg.s3_addressing_style == "path"


def test_complete_minio_and_selectel_settings_enable_storage(monkeypatch: pytest.MonkeyPatch) -> None:
    minio = _make_settings(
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

    selectel = _make_settings(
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
        _make_settings(monkeypatch, S3_ENDPOINT_URL="http://minio:9000", S3_BUCKET="moneyhelper")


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
        _make_settings(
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
        _make_settings(monkeypatch, S3_KEY_PREFIX=bad_prefix)


def test_file_max_bytes_must_be_positive(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError):
        _make_settings(monkeypatch, FILE_MAX_BYTES="0")
