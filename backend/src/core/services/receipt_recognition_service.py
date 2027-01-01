import asyncio
import resource
import time
from collections.abc import Awaitable, Callable, Sequence
from itertools import batched
from pathlib import Path

from pydantic import ValidationError

from core.entities import ExpensePreviewJobError, ReceiptQR, normalize_expense_position_unit
from core.exceptions import ExpensePreviewUnavailableError, ReceiptRecognitionError
from core.protocols.utils import (
    FiscalReceiptProtocol,
    ReceiptLLMProtocol,
    S3ObjectReaderProtocol,
    S3PresignedGetUrlProtocol,
)
from core.schemas import (
    ClassifiedReceiptRow,
    ExpensePreviewFailureMetadata,
    ExpensePreviewFailureTrace,
    ExpensePreviewJobInput,
    ExpensePreviewJobResult,
    ExtractedPosition,
    ExtractedReceipt,
    ReceiptResponseMetadata,
    RecognitionImage,
)

from .receipt_preview_service import ReceiptPreviewService

_CGROUP_LIMITS = (Path("/sys/fs/cgroup/memory.max"), Path("/sys/fs/cgroup/memory/memory.limit_in_bytes"))
_UNLIMITED_MEMORY = 1 << 60


def _memory_limit() -> int | None:
    for path in _CGROUP_LIMITS:
        try:
            raw = path.read_text(encoding="utf-8").strip()
        except OSError:
            continue
        if not raw or raw == "max":
            return None
        try:
            value = int(raw)
        except ValueError:
            return None
        return None if value >= _UNLIMITED_MEMORY else value
    return None


def _row_id_stats(
    rows: Sequence[ClassifiedReceiptRow], expected: list[ExtractedPosition]
) -> tuple[int, int, int, int]:
    received = [row.row_id for row in rows]
    expected_ids = [position.row_id for position in expected]
    unique = set(received)
    return len(expected_ids), len(received), len(received) - len(unique), len(set(expected_ids) - unique)


def _by_row_id[T: ClassifiedReceiptRow](
    rows: list[T],
    expected: list[ExtractedPosition],
    metadata: ReceiptResponseMetadata | None,
    trace: ExpensePreviewFailureTrace | None = None,
    raw_response: str = "",
) -> dict[str, T]:
    by_id = {row.row_id: row for row in rows}
    if len(rows) != len(by_id) or by_id.keys() != {position.row_id for position in expected}:
        if trace is not None:
            expected_count, received_count, duplicates, missing = _row_id_stats(rows, expected)
            trace.check = "row_id"
            trace.expected_row_count = expected_count
            trace.received_row_count = received_count
            trace.duplicate_row_count = duplicates
            trace.missing_row_count = missing
        raise ReceiptRecognitionError(
            ExpensePreviewJobError.INVALID_RESPONSE,
            "Модель вернула неверный набор строк",
            metadata=metadata,
            validation=(("rows[].row_id", "Каждая исходная строка должна присутствовать ровно один раз"),),
            raw_response=raw_response,
        )
    return by_id


def _failure_metadata(trace: ExpensePreviewFailureTrace) -> ExpensePreviewFailureMetadata:
    response = trace.response
    duration = None
    if trace.stage_started_at is not None:
        duration = int((time.perf_counter() - trace.stage_started_at) * 1000)
    return ExpensePreviewFailureMetadata(
        stage=trace.stage,
        file_number=trace.file_number,
        batch_number=trace.batch_number,
        model=response.model if response is not None else None,
        provider=response.provider if response is not None else None,
        generation_id=response.generation_id if response is not None else None,
        http_status=response.http_status if response is not None else None,
        finish_reason=response.finish_reason if response is not None else None,
        native_finish_reason=response.native_finish_reason if response is not None else None,
        refusal=response.refusal if response is not None else None,
        response_bytes=response.response_bytes if response is not None else None,
        prompt_tokens=response.prompt_tokens if response is not None else None,
        completion_tokens=response.completion_tokens if response is not None else None,
        cost=response.cost if response is not None else None,
        check=trace.check,
        validation=trace.validation,
        expected_row_count=trace.expected_row_count,
        received_row_count=trace.received_row_count,
        duplicate_row_count=trace.duplicate_row_count,
        missing_row_count=trace.missing_row_count,
        invalid_category_count=trace.invalid_category_count,
        invalid_category_ids=trace.invalid_category_ids,
        file_type=trace.file_type,
        file_size=trace.file_size,
        image_width=trace.image_width
        if trace.image_width is not None
        else (response.original_width if response is not None else None),
        image_height=trace.image_height
        if trace.image_height is not None
        else (response.original_height if response is not None else None),
        prepared_bytes=response.prepared_bytes if response is not None else None,
        prepared_width=response.prepared_width if response is not None else None,
        prepared_height=response.prepared_height if response is not None else None,
        position_count=trace.position_count,
        category_count=trace.category_count,
        stage_duration_ms=duration,
        provider_duration_ms=response.duration_ms if response is not None else None,
        ru_maxrss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        memory_limit_bytes=_memory_limit(),
    )


class ReceiptRecognitionService:
    def __init__(
        self,
        llm: ReceiptLLMProtocol,
        fiscal: FiscalReceiptProtocol,
        preview: ReceiptPreviewService,
        batch_size: int,
        timeout: float,
        image_mode: str = "inline",
    ) -> None:
        self._llm = llm
        self._fiscal = fiscal
        self._preview = preview
        self._batch_size = batch_size
        self._timeout = timeout
        self._image_mode = image_mode

    def failure_metadata(self, trace: ExpensePreviewFailureTrace) -> ExpensePreviewFailureMetadata:
        return _failure_metadata(trace)

    async def process(
        self,
        data: ExpensePreviewJobInput,
        storage: Callable[[], S3ObjectReaderProtocol],
        save: Callable[[list[ExtractedReceipt]], Awaitable[bool]] | None = None,
        active: Callable[[], Awaitable[bool]] | None = None,
        stage: Callable[[str, int | None], None] | None = None,
        diagnostics: ExpensePreviewFailureTrace | None = None,
        presigner: Callable[[], S3PresignedGetUrlProtocol] | None = None,
    ) -> ExpensePreviewJobResult | None:
        if diagnostics is not None:
            diagnostics.category_count = len(data.context.categories)
        try:
            return await self._process(data, storage, save, active, stage, diagnostics, presigner)
        except Exception as exc:
            if diagnostics is not None:
                self._capture(diagnostics, exc)
            raise

    async def _process(
        self,
        data: ExpensePreviewJobInput,
        storage: Callable[[], S3ObjectReaderProtocol],
        save: Callable[[list[ExtractedReceipt]], Awaitable[bool]] | None,
        active: Callable[[], Awaitable[bool]] | None,
        stage: Callable[[str, int | None], None] | None,
        diagnostics: ExpensePreviewFailureTrace | None,
        presigner: Callable[[], S3PresignedGetUrlProtocol] | None,
    ) -> ExpensePreviewJobResult | None:
        if data.previous is not None and data.refine_comment is not None:
            self._mark(diagnostics, stage, "refine", None)
            async with asyncio.timeout(self._timeout):
                refined_receipts, metadata = await self._refine(data, data.refine_comment, diagnostics)
            return self._build(data, refined_receipts, metadata)
        receipts = data.extracted
        if receipts is None:
            if data.qrraw is not None:
                self._mark(diagnostics, stage, "qr", None)
                receipts = [await self._fiscal.fetch(ReceiptQR.parse(data.qrraw))]
            else:
                self._mark(diagnostics, stage, "extract_photo", None)
                photo_receipts = await self._extract_photos(data, storage, presigner, active, stage, diagnostics)
                if photo_receipts is None:
                    return None
                receipts = photo_receipts
            if stage is not None and data.qrraw is None:
                stage("extract_photo", None)
            if save is not None and not await save(receipts):
                return None
        self._mark(diagnostics, stage, "classify", None)
        receipts = await self._classify(data, receipts, diagnostics)
        return self._build(data, receipts)

    def _mark(
        self,
        diagnostics: ExpensePreviewFailureTrace | None,
        stage: Callable[[str, int | None], None] | None,
        current: str,
        photo: int | None,
    ) -> None:
        if stage is not None:
            stage(current, photo)
        if diagnostics is not None:
            diagnostics.stage = current
            diagnostics.file_number = photo
            diagnostics.batch_number = None
            diagnostics.stage_started_at = time.perf_counter()
            diagnostics.response = None
            diagnostics.raw_response = ""
            diagnostics.validation = None
            diagnostics.check = None
            diagnostics.expected_row_count = None
            diagnostics.received_row_count = None
            diagnostics.duplicate_row_count = None
            diagnostics.missing_row_count = None
            diagnostics.invalid_category_count = None
            diagnostics.invalid_category_ids = None

    def _capture(self, diagnostics: ExpensePreviewFailureTrace, exc: Exception) -> None:
        metadata = getattr(exc, "metadata", None)
        if isinstance(metadata, ReceiptResponseMetadata):
            diagnostics.response = metadata
        raw = getattr(exc, "raw_response", None)
        if isinstance(raw, str) and raw:
            diagnostics.raw_response = raw
        validation = getattr(exc, "validation", ())
        if validation:
            diagnostics.validation = [list(item) for item in validation]
        classify_invalid = diagnostics.stage == "classify" and diagnostics.check is None
        if classify_invalid and isinstance(exc, ReceiptRecognitionError):
            if exc.code == ExpensePreviewJobError.INVALID_RESPONSE:
                diagnostics.check = "schema"
                rows = diagnostics.position_count
                if rows is not None:
                    diagnostics.expected_row_count = rows

    def _build(
        self,
        data: ExpensePreviewJobInput,
        receipts: list[ExtractedReceipt],
        metadata: ReceiptResponseMetadata | None = None,
    ) -> ExpensePreviewJobResult:
        try:
            return self._preview.build(data, receipts)
        except ValidationError as exc:
            raise ReceiptRecognitionError.from_validation(exc, metadata) from None

    async def _extract_photos(
        self,
        data: ExpensePreviewJobInput,
        storage: Callable[[], S3ObjectReaderProtocol],
        presigner: Callable[[], S3PresignedGetUrlProtocol] | None,
        active: Callable[[], Awaitable[bool]] | None,
        stage: Callable[[str, int | None], None] | None,
        diagnostics: ExpensePreviewFailureTrace | None,
    ) -> list[ExtractedReceipt] | None:
        receipts = []
        index = 0
        reader: S3ObjectReaderProtocol | None = None
        signer: S3PresignedGetUrlProtocol | None = None
        for file_number, file_ref in enumerate(data.files, start=1):
            self._mark(diagnostics, stage, "extract_photo", file_number)
            if diagnostics is not None:
                diagnostics.file_type = file_ref.content_type
                diagnostics.file_size = file_ref.size_bytes if file_ref.size_bytes is not None else None
                diagnostics.image_width = file_ref.image_width
                diagnostics.image_height = file_ref.image_height
            if active is not None and not await active():
                return None
            if self._image_mode == "url":
                if presigner is None:
                    raise ExpensePreviewUnavailableError("Распознавание расходов не настроено")
                if signer is None:
                    signer = presigner()
                image = RecognitionImage(
                    media_type=file_ref.content_type,
                    url=await signer.presigned_get_url(file_ref.storage_key),
                )
            else:
                if reader is None:
                    reader = storage()
                payload = await reader.get_object(file_ref.storage_key)
                image = RecognitionImage(media_type=file_ref.content_type, data=payload)
                if diagnostics is not None and diagnostics.file_size is None:
                    diagnostics.file_size = len(payload)
            try:
                async with asyncio.timeout(self._timeout):
                    extraction = await self._llm.extract(image, categories=(), comment=None)
            finally:
                del image
            if diagnostics is not None:
                diagnostics.response = extraction.metadata
                diagnostics.raw_response = extraction.raw_response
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
        if diagnostics is not None:
            diagnostics.position_count = index
        return receipts

    async def _classify(
        self,
        data: ExpensePreviewJobInput,
        receipts: list[ExtractedReceipt],
        diagnostics: ExpensePreviewFailureTrace | None,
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
        if diagnostics is not None:
            diagnostics.position_count = len(needs_llm)
            diagnostics.category_count = len(categories)
        by_id: dict[str, ClassifiedReceiptRow] = {}
        for batch_number, batch in enumerate(batched(needs_llm, self._batch_size, strict=False), start=1):
            rows = list(batch)
            if diagnostics is not None:
                diagnostics.batch_number = batch_number
                diagnostics.response = None
                diagnostics.raw_response = ""
            async with asyncio.timeout(self._timeout):
                response = await self._llm.classify(
                    rows,
                    categories=categories,
                    comment=data.request.comment,
                    units_only=only is not None,
                )
            if diagnostics is not None:
                diagnostics.response = response.metadata
                diagnostics.raw_response = response.raw_response
            batch_by_id = _by_row_id(response.rows, rows, response.metadata, diagnostics, response.raw_response)
            invalid_ids = []
            for row in response.rows:
                unexpected = only is None and row.category_id not in allowed
                unexpected = unexpected or (only is not None and row.category_id is not None)
                if unexpected:
                    invalid_ids.append(str(row.category_id))
            if invalid_ids:
                if diagnostics is not None:
                    diagnostics.check = "category"
                    diagnostics.invalid_category_count = len(invalid_ids)
                    diagnostics.invalid_category_ids = invalid_ids
                    expected_count, received_count, duplicates, missing = _row_id_stats(response.rows, rows)
                    diagnostics.expected_row_count = expected_count
                    diagnostics.received_row_count = received_count
                    diagnostics.duplicate_row_count = duplicates
                    diagnostics.missing_row_count = missing
                raise ReceiptRecognitionError(
                    ExpensePreviewJobError.INVALID_RESPONSE,
                    "Модель вернула недопустимую категорию",
                    metadata=response.metadata,
                    validation=(("rows[].category_id", "Категория недопустима для этой пачки"),),
                    raw_response=response.raw_response,
                )
            by_id.update(batch_by_id)
        result = []
        for receipt in receipts:
            positions = []
            for position in receipt.positions:
                choice = by_id.get(position.row_id or "")
                category_id = only if only is not None else choice.category_id if choice is not None else None
                unit = position.fiscal_unit
                if qr and unit is None:
                    unit = normalize_expense_position_unit(choice.unit if choice is not None else None) or "шт"
                positions.append(position.model_copy(update={"category_id": category_id, "fiscal_unit": unit}))
            result.append(receipt.model_copy(update={"positions": positions}))
        return result

    async def _refine(
        self,
        data: ExpensePreviewJobInput,
        remark: str,
        diagnostics: ExpensePreviewFailureTrace | None,
    ) -> tuple[list[ExtractedReceipt], ReceiptResponseMetadata | None]:
        previous = data.previous
        if previous is None:
            raise ExpensePreviewUnavailableError("Нет результата для доработки")
        categories = data.context.categories
        allowed = {category.id for category in categories}
        comment = data.request.comment
        if diagnostics is not None:
            diagnostics.position_count = sum(len(receipt.positions) for receipt in previous.receipts)
            diagnostics.category_count = len(categories)
        if data.qrraw is None:
            photo_response = await self._llm.refine(
                previous, remark=remark, categories=categories if len(categories) > 1 else (), comment=comment
            )
            if diagnostics is not None:
                diagnostics.response = photo_response.metadata
                diagnostics.raw_response = photo_response.raw_response
            if len(categories) > 1 and any(
                position.category_id not in allowed
                for receipt in photo_response.receipts
                for position in receipt.positions
            ):
                invalid = [
                    str(position.category_id)
                    for receipt in photo_response.receipts
                    for position in receipt.positions
                    if position.category_id not in allowed
                ]
                if diagnostics is not None:
                    diagnostics.check = "category"
                    diagnostics.invalid_category_count = len(invalid)
                    diagnostics.invalid_category_ids = invalid
                raise ReceiptRecognitionError(
                    ExpensePreviewJobError.INVALID_RESPONSE,
                    "Модель вернула недопустимую категорию",
                    metadata=photo_response.metadata,
                    validation=(("receipts[].positions[].category_id", "Категория отсутствует среди допустимых"),),
                    raw_response=photo_response.raw_response,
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
            ], photo_response.metadata
        qr_response = await self._llm.refine_qr(previous, remark=remark, categories=categories, comment=comment)
        if diagnostics is not None:
            diagnostics.response = qr_response.metadata
            diagnostics.raw_response = qr_response.raw_response
        expected = [position for receipt in previous.receipts for position in receipt.positions]
        by_id = _by_row_id(qr_response.rows, expected, qr_response.metadata, diagnostics, qr_response.raw_response)
        receipts = []
        for receipt in previous.receipts:
            positions = []
            for position in receipt.positions:
                row = by_id[position.row_id or ""]
                category = row.category_id or position.category_id
                unit = normalize_expense_position_unit(row.unit) if row.unit is not None else position.fiscal_unit
                if category not in allowed or unit is None:
                    field = "category_id" if category not in allowed else "unit"
                    if diagnostics is not None and field == "category_id":
                        diagnostics.check = "category"
                        diagnostics.invalid_category_count = 1
                        diagnostics.invalid_category_ids = [str(category)] if category is not None else []
                    raise ReceiptRecognitionError(
                        ExpensePreviewJobError.INVALID_RESPONSE,
                        "Модель вернула недопустимые правки фискальной позиции",
                        metadata=qr_response.metadata,
                        validation=((f"rows[].{field}", "Правка недопустима"),),
                        raw_response=qr_response.raw_response,
                    )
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
        return receipts, qr_response.metadata
