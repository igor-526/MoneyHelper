import json
from base64 import b64decode
from dataclasses import replace
from datetime import date
from decimal import Decimal
from io import BytesIO
from uuid import uuid4

import httpx
import pytest
from PIL import Image

from clients.ai import _MAX_WORKING_PIXELS, OpenAIReceiptExtractor, OpenAIReceiptOptions, image_data_url
from core.entities import ExpensePreviewJobError
from core.exceptions import ExpensePreviewTimeoutError, ExpensePreviewUnavailableError, ReceiptRecognitionError
from core.schemas import ReceiptCollection, RecognitionCategory, RecognitionImage


@pytest.fixture
def options() -> OpenAIReceiptOptions:
    return OpenAIReceiptOptions(
        "fixture-secret", "https://openrouter.ai/api/v1", "fixture-model", 0, 100, 32768, 4096, 1
    )


@pytest.fixture
def image() -> RecognitionImage:
    source = BytesIO()
    Image.new("RGBA", (32, 32), (0, 0, 0, 0)).save(source, format="PNG")
    return RecognitionImage(media_type="image/png", data=source.getvalue())


def _receipt(*, currency: str = "VND", amount: str = "15000", occurred_at: str | None = None) -> dict:
    return {
        "currency": currency,
        "occurred_at": occurred_at,
        "total": amount,
        "positions": [{"name": "Nestea", "amount": amount, "quantity": "2"}],
    }


def _completion(content: object, finish_reason: str = "stop") -> httpx.Response:
    return httpx.Response(
        200,
        json={"choices": [{"finish_reason": finish_reason, "message": {"content": json.dumps(content)}}]},
    )


async def test_one_image_with_multiple_receipts_and_classification(
    options: OpenAIReceiptOptions, image: RecognitionImage
) -> None:
    categories = RecognitionCategory(id=uuid4(), path="Напитки"), RecognitionCategory(id=uuid4(), path="Еда")
    calls = []

    def respond(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        assert str(request.url) == "https://openrouter.ai/api/v1/chat/completions"
        assert request.headers["Authorization"] == "Bearer fixture-secret"
        payload = json.loads(request.content)
        assert payload["model"] == "fixture-model"
        assert payload["provider"] == {"require_parameters": True}
        assert payload["max_completion_tokens"] == options.max_output_tokens
        assert payload["temperature"] == 0
        assert payload["response_format"]["json_schema"]["strict"]
        receipt_schema = payload["response_format"]["json_schema"]["schema"]["properties"]["receipts"]["items"]
        assert set(receipt_schema["required"]) == {"currency", "occurred_at", "total", "positions"}
        position_schema = receipt_schema["properties"]["positions"]["items"]
        assert set(position_schema["required"]) == {"name", "quantity", "amount", "category_id"}
        context, photo = payload["messages"][1]["content"]
        assert json.loads(context["text"])["allowed_categories"] == [
            {"id": str(category.id), "path": category.path} for category in categories
        ]
        assert photo["type"] == "image_url"
        data_url = photo["image_url"]["url"]
        assert data_url.startswith("data:image/jpeg;base64,")
        jpeg = b64decode(data_url.split(",")[1])
        assert len(jpeg) <= options.max_image_bytes
        with Image.open(BytesIO(jpeg)) as loaded:
            assert loaded.getpixel((0, 0)) == (255, 255, 255)
        first = _receipt(occurred_at="2026-12-07")
        first["positions"][0]["category_id"] = str(categories[0].id)
        second = _receipt(currency="CNY", amount="15.35")
        second["positions"][0]["category_id"] = str(categories[1].id)
        return _completion({"receipts": [first, second]})

    result = await OpenAIReceiptExtractor(options, httpx.MockTransport(respond)).extract(image, categories=categories)
    assert len(calls) == 1
    assert [receipt.occurred_at for receipt in result.receipts] == [date(2026, 12, 7), None]
    assert [receipt.total for receipt in result.receipts] == [Decimal(15000), Decimal("15.35")]
    assert [receipt.positions[0].category_id for receipt in result.receipts] == [item.id for item in categories]
    assert result.receipts[0].positions[0].quantity == "2"


@pytest.mark.parametrize("selected_count", [0, 1])
async def test_positions_are_always_extracted_even_without_classification(
    options: OpenAIReceiptOptions, image: RecognitionImage, selected_count: int
) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/chat/completions"
        payload = json.loads(request.content)
        assert "provider" not in payload
        assert "temperature" not in payload
        receipt_schema = payload["response_format"]["json_schema"]["schema"]["properties"]["receipts"]["items"]
        position_schema = receipt_schema["properties"]["positions"]["items"]
        assert set(position_schema["required"]) == {"name", "quantity", "amount"}
        assert [part["type"] for part in payload["messages"][1]["content"]] == ["image_url"]
        receipt = _receipt(currency="RUB", amount="50")
        receipt["positions"] = [
            {"name": "Чай Twinings", "amount": "40", "quantity": "1 пачка"},
            {"name": "Яблоки", "amount": "10", "quantity": "0.35 кг"},
        ]
        return _completion({"receipts": [receipt]})

    extractor = OpenAIReceiptExtractor(
        replace(options, base_url="https://compatible.example/v1/", temperature=None), httpx.MockTransport(respond)
    )
    categories = tuple(RecognitionCategory(id=uuid4(), path="Категория") for _ in range(selected_count))
    result = await extractor.extract(image, categories=categories)
    positions = result.receipts[0].positions
    assert [position.amount for position in positions] == [Decimal(40), Decimal(10)]
    assert [position.name for position in positions] == ["Чай Twinings", "Яблоки"]
    assert [position.quantity for position in positions] == ["1 пачка", "0.35 кг"]
    assert all(position.category_id is None for position in positions)


async def test_extractor_rejects_category_outside_requested_list(
    options: OpenAIReceiptOptions, image: RecognitionImage
):
    categories = RecognitionCategory(id=uuid4(), path="Напитки"), RecognitionCategory(id=uuid4(), path="Еда")
    receipt = _receipt()
    receipt["positions"][0]["category_id"] = str(uuid4())
    extractor = OpenAIReceiptExtractor(options, httpx.MockTransport(lambda _: _completion({"receipts": [receipt]})))

    with pytest.raises(ReceiptRecognitionError, match="недопустимую категорию") as exc:
        await extractor.extract(image, categories=categories)
    assert exc.value.code is ExpensePreviewJobError.INVALID_RESPONSE


@pytest.mark.parametrize("status", [400, 401, 429, 500])
async def test_provider_errors_hide_response_content(
    options: OpenAIReceiptOptions, image: RecognitionImage, status: int
):
    def respond(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status, text="Чувствительный ответ")

    extractor = OpenAIReceiptExtractor(options, httpx.MockTransport(respond))
    with pytest.raises(ReceiptRecognitionError) as exc:
        await extractor.extract(image, categories=())
    assert exc.value.code is ExpensePreviewJobError.PROVIDER_ERROR
    assert "Чувствительный" not in str(exc.value)


async def test_missing_key_does_not_call_transport(options: OpenAIReceiptOptions, image: RecognitionImage) -> None:
    def unexpected(_: httpx.Request) -> httpx.Response:
        pytest.fail("Запрос провайдеру без ключа недопустим")

    extractor = OpenAIReceiptExtractor(replace(options, api_key=""), httpx.MockTransport(unexpected))
    with pytest.raises(ExpensePreviewUnavailableError):
        await extractor.extract(image, categories=())


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, content=b"x" * 33_000),
        _completion({"receipts": [_receipt(amount="42.501")]}),
        _completion({"receipts": [_receipt(occurred_at="31/02/2026")]}),
        _completion({"receipts": [_receipt(currency="RUB", amount="50")]}, "length"),
        httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": None}}]}),
    ],
)
async def test_invalid_large_or_truncated_output_is_rejected(
    options: OpenAIReceiptOptions,
    image: RecognitionImage,
    response: httpx.Response,
) -> None:
    extractor = OpenAIReceiptExtractor(options, httpx.MockTransport(lambda _: response))
    with pytest.raises(ReceiptRecognitionError) as exc:
        await extractor.extract(image, categories=())
    assert exc.value.code is ExpensePreviewJobError.INVALID_RESPONSE


async def test_provider_timeout_maps_to_preview_timeout(
    options: OpenAIReceiptOptions, image: RecognitionImage
) -> None:
    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Таймаут чтения", request=request)

    extractor = OpenAIReceiptExtractor(options, httpx.MockTransport(timeout))
    with pytest.raises(ExpensePreviewTimeoutError):
        await extractor.extract(image, categories=())


def test_provider_image_normalization_applies_orientation_and_removes_exif() -> None:
    photo = Image.new("RGB", (120, 60), "white")
    exif = photo.getexif()
    exif[274] = 6
    exif[315] = "Метаданные телефона"
    with BytesIO() as source:
        photo.save(source, format="JPEG", exif=exif)
        encoded = image_data_url(RecognitionImage(media_type="image/jpeg", data=source.getvalue()), 4096)
    with Image.open(BytesIO(b64decode(encoded.split(",")[1]))) as provider_image:
        assert provider_image.size == (60, 120)
        assert not provider_image.getexif()


async def test_description_and_comment_reach_prompt_and_refine_sends_no_image(
    options: OpenAIReceiptOptions, image: RecognitionImage
) -> None:
    categories = (
        RecognitionCategory(id=uuid4(), path="Еда", description="Молоко, сыр"),
        RecognitionCategory(id=uuid4(), path="Напитки"),
    )
    payloads = []

    def respond(request: httpx.Request) -> httpx.Response:
        payloads.append(json.loads(request.content))
        position = {**_receipt()["positions"][0], "category_id": str(categories[0].id)}
        return _completion({"receipts": [{**_receipt(), "positions": [position]}]})

    extractor = OpenAIReceiptExtractor(options, httpx.MockTransport(respond))
    first = await extractor.extract(image, categories=categories, comment="молоко в еду")
    await extractor.refine(first, remark="Объедини позиции", categories=categories, comment="молоко в еду")

    context = json.loads(payloads[0]["messages"][1]["content"][0]["text"])
    assert context["user_comment"] == "молоко в еду"
    assert context["allowed_categories"][0]["description"] == "Молоко, сыр"
    assert "description" not in context["allowed_categories"][1]
    refine_content = payloads[1]["messages"][1]["content"]
    assert [part["type"] for part in refine_content] == ["text"]
    refine_context = json.loads(refine_content[0]["text"])
    assert refine_context["user_remark"] == "Объедини позиции"
    assert refine_context["user_comment"] == "молоко в еду"
    assert refine_context["previous_receipts"][0]["total"] == "15000"
    assert refine_context["allowed_categories"] == context["allowed_categories"]


@pytest.mark.parametrize("refine", [False, True])
@pytest.mark.parametrize(
    ("total", "amounts", "code"),
    [
        ("0", ["15000"], ExpensePreviewJobError.NO_PRICES),
        ("15000", ["0", "0"], ExpensePreviewJobError.NO_PRICES),
        ("15000", ["15000", "0"], None),
        ("15000", [], ExpensePreviewJobError.INVALID_RESPONSE),
        ("0", ["-2"], ExpensePreviewJobError.INVALID_RESPONSE),
        ("-1", ["1"], ExpensePreviewJobError.INVALID_RESPONSE),
        ("0", ["секретная сумма"], ExpensePreviewJobError.INVALID_RESPONSE),
        ("0.000000001", ["0"], ExpensePreviewJobError.INVALID_RESPONSE),
        (None, ["0"], ExpensePreviewJobError.INVALID_RESPONSE),
    ],
)
async def test_photo_receipt_prices(
    options: OpenAIReceiptOptions,
    image: RecognitionImage,
    refine: bool,
    total: str | None,
    amounts: list[str],
    code: ExpensePreviewJobError | None,
) -> None:
    receipt = {
        **_receipt(currency="RUB"),
        "total": total,
        "positions": [{"name": "Чай", "quantity": "1", "amount": amount} for amount in amounts],
    }
    extractor = OpenAIReceiptExtractor(options, httpx.MockTransport(lambda _: _completion({"receipts": [receipt]})))
    previous = ReceiptCollection.model_validate({"receipts": [_receipt()]})

    async def recognize() -> ReceiptCollection:
        if refine:
            return await extractor.refine(previous, remark="Уточни цены", categories=())
        return await extractor.extract(image, categories=())

    if code is not None:
        with pytest.raises(ReceiptRecognitionError) as exc:
            await recognize()
        assert exc.value.code is code
    else:
        result = await recognize()
        assert [row.amount for row in result.receipts[0].positions] == [Decimal(amount) for amount in amounts]


async def test_empty_receipt_list_is_only_no_receipt_during_extraction(
    options: OpenAIReceiptOptions, image: RecognitionImage
) -> None:
    extractor = OpenAIReceiptExtractor(options, httpx.MockTransport(lambda _: _completion({"receipts": []})))
    with pytest.raises(ReceiptRecognitionError) as extraction:
        await extractor.extract(image, categories=())
    assert extraction.value.code is ExpensePreviewJobError.NO_RECEIPT
    with pytest.raises(ReceiptRecognitionError) as refinement:
        await extractor.refine(
            ReceiptCollection.model_validate({"receipts": [_receipt()]}), remark="Уточни", categories=()
        )
    assert refinement.value.code is ExpensePreviewJobError.INVALID_RESPONSE


@pytest.mark.parametrize(
    ("error_location", "code"),
    [
        ("response", ExpensePreviewJobError.PROVIDER_ERROR),
        ("choice", ExpensePreviewJobError.PROVIDER_ERROR),
        (None, ExpensePreviewJobError.INVALID_RESPONSE),
    ],
)
async def test_refusal_and_structured_provider_error_precedence(
    options: OpenAIReceiptOptions,
    image: RecognitionImage,
    error_location: str | None,
    code: ExpensePreviewJobError,
) -> None:
    choice = {"finish_reason": "секрет завершения", "message": {"refusal": "секрет отказа", "content": None}}
    response = {"choices": [choice], "usage": {"completion_tokens": 23}}
    if error_location == "response":
        response["error"] = {"message": "секрет ошибки"}
    elif error_location == "choice":
        choice["error"] = {"message": "секрет ошибки"}
    extractor = OpenAIReceiptExtractor(options, httpx.MockTransport(lambda _: httpx.Response(200, json=response)))
    with pytest.raises(ReceiptRecognitionError) as exc:
        await extractor.extract(image, categories=())
    assert exc.value.code is code
    assert exc.value.metadata is not None
    assert exc.value.metadata.finish_reason == "unknown"
    assert exc.value.metadata.refusal == "model_refused"
    assert exc.value.metadata.completion_tokens == 23
    assert "секрет" not in str(exc.value)


async def test_provider_transport_error_hides_request_url(
    options: OpenAIReceiptOptions, image: RecognitionImage
) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"Сбой соединения: {request.url}?token=секрет", request=request)

    extractor = OpenAIReceiptExtractor(options, httpx.MockTransport(respond))
    with pytest.raises(ReceiptRecognitionError) as exc:
        await extractor.extract(image, categories=())
    assert exc.value.code is ExpensePreviewJobError.PROVIDER_ERROR
    assert exc.value.metadata is not None
    assert exc.value.metadata.http_status is None
    assert exc.value.metadata.model == "fixture-model"
    assert "секрет" not in str(exc.value)


async def test_response_metadata_belongs_to_current_call_only(
    options: OpenAIReceiptOptions, image: RecognitionImage
) -> None:
    calls = 0

    def respond(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(
                200,
                json={
                    "id": "gen-first",
                    "provider": "FirstHost",
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "native_finish_reason": "stop",
                            "message": {"content": json.dumps({"receipts": [_receipt()]})},
                        }
                    ],
                    "usage": {"prompt_tokens": 11, "completion_tokens": 7, "cost": 0.12},
                },
            )
        return httpx.Response(502, text="второй-ответ")

    extractor = OpenAIReceiptExtractor(options, httpx.MockTransport(respond))
    first = await extractor.extract(image, categories=())
    assert first.metadata is not None
    assert first.metadata.generation_id == "gen-first"
    assert first.metadata.provider == "FirstHost"
    assert first.metadata.prompt_tokens == 11
    assert first.metadata.completion_tokens == 7
    assert first.metadata.cost == 0.12
    assert first.metadata.http_status == 200
    assert first.metadata.response_bytes is not None
    assert first.raw_response
    with pytest.raises(ReceiptRecognitionError) as exc:
        await extractor.extract(image, categories=())
    assert exc.value.metadata is not None
    assert exc.value.metadata.generation_id is None
    assert exc.value.metadata.provider is None
    assert exc.value.metadata.prompt_tokens is None
    assert exc.value.metadata.http_status == 502
    assert "gen-first" not in (exc.value.raw_response or "")


async def test_url_mode_sends_presigned_link_without_preparing_jpeg(
    options: OpenAIReceiptOptions, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = "https://s3.example/ws/photo.jpg?X-Amz-Expires=300&X-Amz-Signature=secret-signature"
    image = RecognitionImage(media_type="image/jpeg", url=url)

    def boom(*_args: object, **_kwargs: object) -> None:
        pytest.fail("Режим url не должен готовить JPEG")

    monkeypatch.setattr("clients.ai._prepare_jpeg", boom)

    def respond(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        photo = payload["messages"][1]["content"][-1]
        assert photo["image_url"]["url"] == url
        assert not photo["image_url"]["url"].startswith("data:")
        return _completion({"receipts": [_receipt(currency="RUB", amount="50")]})

    result = await OpenAIReceiptExtractor(options, httpx.MockTransport(respond)).extract(image, categories=())
    assert result.metadata is not None
    assert result.metadata.prepared_bytes is None


async def test_inline_mode_still_prepares_data_url(options: OpenAIReceiptOptions, image: RecognitionImage) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        data_url = payload["messages"][1]["content"][-1]["image_url"]["url"]
        assert data_url.startswith("data:image/jpeg;base64,")
        return _completion({"receipts": [_receipt(currency="RUB", amount="50")]})

    result = await OpenAIReceiptExtractor(options, httpx.MockTransport(respond)).extract(image, categories=())
    assert result.metadata is not None
    assert result.metadata.prepared_bytes is not None


def test_resize_uses_reducing_gap_and_keeps_working_pixel_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}
    original = Image.Image.thumbnail

    def thumbnail(
        self: Image.Image,
        size: tuple[float, float],
        resample: Image.Resampling = Image.Resampling.BICUBIC,
        reducing_gap: float | None = 2.0,
    ) -> None:
        captured["reducing_gap"] = reducing_gap
        original(self, size, resample, reducing_gap=reducing_gap)

    monkeypatch.setattr(Image.Image, "thumbnail", thumbnail)
    source = BytesIO()
    Image.new("RGB", (32, 32), "white").save(source, format="JPEG")
    image_data_url(RecognitionImage(media_type="image/jpeg", data=source.getvalue()), 4096)
    assert captured["reducing_gap"] == 2.0
    assert _MAX_WORKING_PIXELS == 12_000_000
