import hashlib
import json
import re
from decimal import Decimal
from uuid import UUID

from pydantic import TypeAdapter, ValidationError

from core.entities import ReceiptQR
from core.exceptions import ClientError
from core.schemas import ExpensePreviewJobInput, ExpensePreviewLimits, PositiveMoney
from core.schemas.api import ExpensePreviewInput, ExpensePreviewJobRequest, ReceiptQRPreviewInput, ReceiptQRValidated

from .expense_preview_context_service import ExpensePreviewContextService
from .expense_preview_job_service import ExpensePreviewJobService


class ExpensePreviewSubmissionService:
    def __init__(
        self, jobs: ExpensePreviewJobService, context: ExpensePreviewContextService, limits: ExpensePreviewLimits
    ) -> None:
        self._jobs = jobs
        self._context = context
        self._limits = limits

    async def submit(self, workspace_id: UUID, user_id: UUID, key: UUID, body: ExpensePreviewInput) -> UUID:
        files = await self._jobs.validate_files(
            workspace_id,
            body.file_ids,
            max_image_bytes=self._limits.image_bytes,
            max_image_pixels=self._limits.image_pixels,
        )
        request = ExpensePreviewJobRequest.model_validate(body.model_dump(exclude={"file_ids"}))
        digest = self._jobs.fingerprint(request, body.file_ids)
        existing = await self._jobs.find_existing(workspace_id, user_id, key, digest)
        if existing is not None:
            return existing
        context = await self._context.read(workspace_id, user_id, body.wallet_id, body.category_ids)
        data = ExpensePreviewJobInput(request=request, context=context, files=files)
        return await self._jobs.enqueue(workspace_id, user_id, key, digest, data)

    @staticmethod
    def validate_qr(qrraw: str) -> ReceiptQRValidated:
        qr = ReceiptQR.parse(qrraw)
        return ReceiptQRValidated(
            receipt_at=qr.receipt_at,
            receipt_total=format(qr.total, ".2f"),
            currency="RUB",
            fn=qr.fn,
            i=qr.i,
            fp=qr.fp,
            n=1,
        )

    async def submit_qr(self, workspace_id: UUID, user_id: UUID, key: UUID, body: ReceiptQRPreviewInput) -> UUID:
        qr = ReceiptQR.parse(body.qrraw)
        category_ids = sorted(set(body.category_ids))
        amount = None
        if body.wallet_amount is not None:
            if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", body.wallet_amount):
                raise ClientError("Некорректная сумма списания")
            try:
                amount = TypeAdapter(PositiveMoney).validate_python(body.wallet_amount).normalize()
            except ValidationError:
                raise ClientError("Некорректная сумма списания") from None
        fingerprint = hashlib.sha256(
            json.dumps(
                [
                    "qr",
                    qr.receipt_at.isoformat(),
                    str(qr.total),
                    qr.fn,
                    int(qr.i),
                    int(qr.fp),
                    str(body.wallet_id),
                    list(map(str, category_ids)),
                    str(amount),
                    body.comment,
                ]
            ).encode()
        ).hexdigest()
        existing = await self._jobs.find_existing(workspace_id, user_id, key, fingerprint)
        if existing is not None:
            return existing
        context = await self._context.read(workspace_id, user_id, body.wallet_id, category_ids)
        if context.currency.code == "RUB":
            if "wallet_amount" in body.model_fields_set:
                raise ClientError("Для рублёвого кошелька сумма берётся из чека")
            payment = qr.total
        else:
            if amount is None:
                raise ClientError("Укажите сумму списания в валюте кошелька")
            quantum = Decimal(1).scaleb(-context.currency.decimal_places)
            if amount != amount.quantize(quantum):
                raise ClientError("Сумма списания не соответствует точности валюты кошелька")
            payment = amount.quantize(quantum)
        request = ExpensePreviewJobRequest(
            wallet_id=body.wallet_id, category_ids=category_ids, wallet_amount=payment, comment=body.comment
        )
        return await self._jobs.enqueue(
            workspace_id,
            user_id,
            key,
            fingerprint,
            ExpensePreviewJobInput(request=request, context=context, files=(), qrraw=qr.raw),
        )
