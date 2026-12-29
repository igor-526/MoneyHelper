import asyncio
from collections.abc import Awaitable, Callable
from itertools import batched
from uuid import UUID

from core.entities import ReceiptQR, normalize_expense_position_unit
from core.exceptions import ExpensePreviewUnavailableError
from core.protocols.utils import FiscalReceiptProtocol, ReceiptLLMProtocol, S3ObjectReaderProtocol
from core.schemas import (
    ClassifiedReceiptRow,
    ExpensePreviewJobInput,
    ExpensePreviewJobResult,
    ExtractedPosition,
    ExtractedReceipt,
    RecognitionImage,
)

from .receipt_preview_service import ReceiptPreviewService


def _by_row_id[T: ClassifiedReceiptRow](rows: list[T], expected: list[ExtractedPosition]) -> dict[str, T]:
    by_id = {row.row_id: row for row in rows}
    if len(rows) != len(by_id) or by_id.keys() != {position.row_id for position in expected}:
        raise ExpensePreviewUnavailableError("Модель вернула неверный набор строк")
    return by_id


class ReceiptRecognitionService:
    def __init__(
        self,
        llm: ReceiptLLMProtocol,
        fiscal: FiscalReceiptProtocol,
        preview: ReceiptPreviewService,
        batch_size: int,
        timeout: float,
    ) -> None:
        self._llm = llm
        self._fiscal = fiscal
        self._preview = preview
        self._batch_size = batch_size
        self._timeout = timeout

    async def process(
        self,
        data: ExpensePreviewJobInput,
        storage: Callable[[], S3ObjectReaderProtocol],
        save: Callable[[list[ExtractedReceipt]], Awaitable[bool]] | None = None,
        active: Callable[[], Awaitable[bool]] | None = None,
    ) -> ExpensePreviewJobResult | None:
        if data.previous is not None and data.refine_comment is not None:
            async with asyncio.timeout(self._timeout):
                refined_receipts = await self._refine(data, data.refine_comment)
            return self._preview.build(data, refined_receipts)
        receipts = data.extracted
        if receipts is None:
            if data.qrraw is not None:
                receipts = [await self._fiscal.fetch(ReceiptQR.parse(data.qrraw))]
            else:
                photo_receipts = await self._extract_photos(data, storage(), active)
                if photo_receipts is None:
                    return None
                receipts = photo_receipts
            if save is not None and not await save(receipts):
                return None
        receipts = await self._classify(data, receipts)
        return self._preview.build(data, receipts)

    async def _extract_photos(
        self,
        data: ExpensePreviewJobInput,
        storage: S3ObjectReaderProtocol,
        active: Callable[[], Awaitable[bool]] | None,
    ) -> list[ExtractedReceipt] | None:
        receipts = []
        index = 0
        for file_ref in data.files:
            if active is not None and not await active():
                return None
            image = RecognitionImage(
                media_type=file_ref.content_type, data=await storage.get_object(file_ref.storage_key)
            )
            try:
                async with asyncio.timeout(self._timeout):
                    extraction = await self._llm.extract(image, categories=(), comment=None)
            finally:
                del image
            for receipt in extraction.receipts:
                positions = []
                for position in receipt.positions:
                    index += 1
                    positions.append(
                        position.model_copy(
                            update={
                                "row_id": str(index),
                                "category_id": None,
                                "fiscal_quantity": None,
                                "fiscal_unit": None,
                            }
                        )
                    )
                receipts.append(receipt.model_copy(update={"positions": positions}))
        return receipts

    async def _classify(
        self,
        data: ExpensePreviewJobInput,
        receipts: list[ExtractedReceipt],
    ) -> list[ExtractedReceipt]:
        qr = data.qrraw is not None
        categories = data.context.categories
        allowed = {category.id for category in categories}
        only = categories[0].id if len(categories) == 1 else None
        needs_llm = [
            position
            for receipt in receipts
            for position in receipt.positions
            if only is None or (qr and position.fiscal_unit is None)
        ]
        by_id: dict[str, ClassifiedReceiptRow] = {}
        for batch in batched(needs_llm, self._batch_size, strict=False):
            rows = list(batch)
            async with asyncio.timeout(self._timeout):
                response = await self._llm.classify(
                    rows,
                    categories=categories,
                    comment=data.request.comment,
                    units_only=only is not None,
                )
            by_id.update(_by_row_id(response.rows, rows))
        result = []
        for receipt in receipts:
            positions = []
            for position in receipt.positions:
                choice = by_id.get(position.row_id or "")
                category_id = only if only is not None else choice.category_id if choice is not None else None
                if category_id not in allowed or (
                    only is not None and choice is not None and choice.category_id is not None
                ):
                    raise ExpensePreviewUnavailableError("Модель вернула недопустимую категорию")
                unit = position.fiscal_unit
                if qr and unit is None:
                    unit = normalize_expense_position_unit(choice.unit if choice is not None else None) or "шт"
                positions.append(position.model_copy(update={"category_id": category_id, "fiscal_unit": unit}))
            result.append(receipt.model_copy(update={"positions": positions}))
        return result

    async def _refine(self, data: ExpensePreviewJobInput, remark: str) -> list[ExtractedReceipt]:
        previous = data.previous
        if previous is None:
            raise ExpensePreviewUnavailableError("Нет результата для доработки")
        categories = data.context.categories
        comment = data.request.comment
        if data.qrraw is None:
            photo_response = await self._llm.refine(
                previous, remark=remark, categories=categories if len(categories) > 1 else (), comment=comment
            )
            return [
                receipt.model_copy(
                    update={
                        "positions": [
                            position.model_copy(update={"fiscal_quantity": None, "fiscal_unit": None})
                            for position in receipt.positions
                        ]
                    }
                )
                for receipt in photo_response.receipts
            ]
        qr_response = await self._llm.refine_qr(previous, remark=remark, categories=categories, comment=comment)
        by_id = _by_row_id(
            qr_response.rows, [position for receipt in previous.receipts for position in receipt.positions]
        )
        allowed: set[UUID] = {category.id for category in categories}
        receipts = []
        for receipt in previous.receipts:
            positions = []
            for position in receipt.positions:
                row = by_id[position.row_id or ""]
                category = row.category_id or position.category_id
                unit = normalize_expense_position_unit(row.unit) if row.unit is not None else position.fiscal_unit
                if category not in allowed or unit is None:
                    raise ExpensePreviewUnavailableError("Модель вернула недопустимые правки")
                positions.append(
                    position.model_copy(
                        update={
                            "category_id": category,
                            "fiscal_unit": unit,
                            "fiscal_quantity": row.quantity if row.quantity is not None else position.fiscal_quantity,
                        }
                    )
                )
            receipts.append(receipt.model_copy(update={"positions": positions}))
        return receipts
