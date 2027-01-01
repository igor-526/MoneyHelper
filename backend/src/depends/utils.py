from datetime import timedelta
from typing import Annotated

from fastapi import Depends

from clients.ai import OpenAIReceiptExtractor, OpenAIReceiptOptions
from clients.proverkacheka import ProverkachekaClient
from core.exceptions import NotFoundError, StorageUnavailableError
from core.protocols.utils import (
    FiscalReceiptProtocol,
    PasswordHasherProtocol,
    ReceiptLLMProtocol,
    S3PresignedGetUrlProtocol,
    S3StorageProtocol,
    S3UrlBuilderProtocol,
)
from core.schemas import ExpensePreviewLimits
from settings import settings
from utils.s3 import S3Options, S3Storage, S3UrlBuilder
from utils.security import Argon2PasswordHasher, JwtTokenService


def get_password_hasher() -> PasswordHasherProtocol:
    return Argon2PasswordHasher()


def get_token_service() -> JwtTokenService:
    """Реализует TokenIssuer и RefreshTokenVerifier и проверяет access-токен; FastAPI кэширует зависимость в рамках
    запроса, поэтому все роли резолвятся в один и тот же экземпляр."""
    return JwtTokenService(
        secret=settings.jwt_secret,
        access_ttl=timedelta(minutes=settings.access_token_ttl_minutes),
        refresh_ttl=timedelta(days=settings.refresh_token_ttl_days),
    )


def get_s3_url_builder() -> S3UrlBuilderProtocol:
    return S3UrlBuilder(settings.s3_public_base_url)


def get_file_max_bytes() -> int:
    return settings.file_max_bytes


def get_s3_key_prefix() -> str:
    return settings.s3_key_prefix


def is_registration_enabled() -> bool:
    return settings.registration_enabled


def _s3_storage() -> S3Storage:
    if not settings.s3_configured:
        raise StorageUnavailableError("Файловое хранилище не настроено")
    return S3Storage(
        S3Options(
            endpoint_url=settings.s3_endpoint_url,
            region=settings.s3_region,
            bucket=settings.s3_bucket,
            access_key_id=settings.s3_access_key_id.get_secret_value().strip(),
            secret_access_key=settings.s3_secret_access_key.get_secret_value().strip(),
            addressing_style=settings.s3_addressing_style,
        )
    )


def get_s3_storage() -> S3StorageProtocol:
    return _s3_storage()


def get_s3_presigner() -> S3PresignedGetUrlProtocol:
    return _s3_storage()


def get_ai_expense_image_mode() -> str:
    return settings.ai_expense_image_mode


def get_receipt_extractor() -> ReceiptLLMProtocol:
    return OpenAIReceiptExtractor(
        OpenAIReceiptOptions(
            api_key=settings.ai_expense_api_key.get_secret_value().strip(),
            base_url=str(settings.ai_expense_base_url),
            model=settings.ai_expense_model,
            temperature=settings.ai_expense_temperature,
            max_output_tokens=settings.ai_expense_max_output_tokens,
            max_response_bytes=settings.ai_expense_max_response_bytes,
            max_image_bytes=settings.ai_expense_provider_image_bytes,
            timeout=settings.ai_expense_timeout,
        )
    )


def get_receipt_recognition_options() -> tuple[int, float]:
    return max(1, min(32, settings.ai_expense_max_output_tokens // 120)), settings.ai_expense_timeout


def get_fiscal_receipt_client() -> FiscalReceiptProtocol:
    return ProverkachekaClient(settings.proverkacheka_api_key.get_secret_value().strip())


def is_llm_enabled() -> bool:
    return bool(settings.ai_expense_api_key.get_secret_value().strip())


def is_qr_enabled() -> bool:
    return is_llm_enabled() and bool(settings.proverkacheka_api_key.get_secret_value().strip())


def is_expense_preview_enabled() -> bool:
    return bool(settings.ai_expense_api_key.get_secret_value().strip()) and settings.s3_configured


def get_expense_preview_limits() -> ExpensePreviewLimits:
    return ExpensePreviewLimits(
        body_bytes=settings.ai_expense_max_body_bytes,
        image_bytes=settings.ai_expense_max_image_bytes,
        image_pixels=settings.ai_expense_max_image_pixels,
    )


QREnabledDep = Annotated[bool, Depends(is_qr_enabled)]
LLMEnabledDep = Annotated[bool, Depends(is_llm_enabled)]


ExpensePreviewEnabledDep = Annotated[bool, Depends(is_expense_preview_enabled)]
ExpensePreviewLimitsDep = Annotated[ExpensePreviewLimits, Depends(get_expense_preview_limits)]
FileMaxBytesDep = Annotated[int, Depends(get_file_max_bytes)]
PasswordHasherDep = Annotated[PasswordHasherProtocol, Depends(get_password_hasher)]
RegistrationEnabledDep = Annotated[bool, Depends(is_registration_enabled)]
S3KeyPrefixDep = Annotated[str, Depends(get_s3_key_prefix)]
S3StorageDep = Annotated[S3StorageProtocol, Depends(get_s3_storage)]
S3UrlBuilderDep = Annotated[S3UrlBuilderProtocol, Depends(get_s3_url_builder)]
TokenServiceDep = Annotated[JwtTokenService, Depends(get_token_service)]


def require_expense_preview_enabled(enabled: ExpensePreviewEnabledDep) -> None:
    if not enabled:
        raise NotFoundError("Распознавание расходов отключено")
