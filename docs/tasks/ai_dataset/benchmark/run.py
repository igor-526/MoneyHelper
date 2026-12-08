"""Воспроизводимое сравнение реального адаптера распознавания чеков."""

import argparse
import asyncio
import hashlib
import json
import random
import re
import statistics
import time
import unicodedata
from collections import Counter
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from urllib.parse import urlsplit
from uuid import NAMESPACE_URL, uuid5

import httpx

from core.entities import Currency
from core.protocols.expense_recognizer import RecognitionCategory, RecognitionImage
from core.schemas.expense_preview_job import (
    ExpensePreviewJobInput,
    ExpensePreviewJobRequest,
)
from core.schemas.receipt_extraction import PhotoExtraction
from core.services.expense_preview import ExpensePreviewContext
from core.services.receipt_extraction import build_receipt_preview
from settings import settings
from utils.openai_receipt_extractor import OpenAIReceiptExtractor, OpenAIReceiptOptions

DIRECTORY = Path(__file__).resolve().parent
DATA = DIRECTORY.parent
SEED = 20261208
MODELS = (
    "google/gemini-3.1-flash-lite",
    "qwen/qwen4-35b-a3b",
    "z-ai/glm-5.3-flash",
    "openai/gpt-6-luna",
    "mistralai/mistral-small-3.2-24b-instruct",
)


def stable_id(value):
    return uuid5(NAMESPACE_URL, "moneyhelper/receipt-benchmark/" + value)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, value):
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
    )


class RecordingTransport(httpx.AsyncHTTPTransport):
    def __init__(self, byte_limit):
        super().__init__(retries=0)
        self.byte_limit = byte_limit
        self.meta = {}

    async def handle_async_request(self, request):
        response = await super().handle_async_request(request)
        self.meta["status"] = response.status_code
        # Поток транспорта отдаёт исходные байты. Адаптер самостоятельно проверяет и разбирает ответ.
        payload = bytearray()
        try:
            async for chunk in response.aiter_bytes():
                if len(payload) + len(chunk) > self.byte_limit:
                    self.meta["too_large"] = True
                    break
                payload.extend(chunk)
        finally:
            await response.aclose()

        if self.meta.get("too_large"):
            payload = bytearray(b" " * (self.byte_limit + 1))
        else:
            try:
                body = json.loads(payload)
                usage = body.get("usage") or {}
                self.meta.update(
                    {
                        "request_id": body.get("id"),
                        "provider": body.get("provider"),
                        "actual_model": body.get("model"),
                        "usage": {
                            field: usage[field]
                            for field in (
                                "prompt_tokens",
                                "completion_tokens",
                                "total_tokens",
                                "cost",
                            )
                            if field in usage
                        },
                    }
                )
                choices = body.get("choices") or []
                if choices:
                    choice = choices[0]
                    self.meta.update(
                        {
                            "finish_reason": choice.get("finish_reason"),
                            "content": choice.get("message", {}).get("content"),
                        }
                    )
                error = body.get("error")
                if isinstance(error, dict):
                    self.meta["error_code"] = error.get("code")
            except (ValueError, AttributeError, TypeError):
                self.meta["invalid_envelope"] = True
        return httpx.Response(
            response.status_code, content=bytes(payload), request=request
        )


def model_options(model):
    return OpenAIReceiptOptions(
        api_key=settings.ai_expense_api_key.get_secret_value().strip(),
        base_url=str(settings.ai_expense_base_url),
        model=model,
        temperature=settings.ai_expense_temperature,
        max_output_tokens=settings.ai_expense_max_output_tokens,
        max_response_bytes=settings.ai_expense_max_response_bytes,
        max_image_bytes=settings.ai_expense_provider_image_bytes,
        timeout=settings.ai_expense_timeout,
    )


async def run_photo(filename, model, categories, limit):
    options = model_options(model)
    transport = RecordingTransport(options.max_response_bytes)
    extractor = OpenAIReceiptExtractor(options, transport)
    image = RecognitionImage("image/jpeg", (DATA / filename).read_bytes())
    async with limit:
        start = time.monotonic()
        row = {"image": filename}
        try:
            async with asyncio.timeout(options.timeout):
                photo = await extractor.extract(image, categories=categories)
            row["extraction"] = photo.model_dump(mode="json")
        except Exception as error:
            row["error"] = type(error).__name__
        row["seconds"] = round(time.monotonic() - start, 3)
        return row | transport.meta


async def run_stage(stage, assignments, categories, raw, path, limit):
    async def run_task(model, task):
        photos = [
            await run_photo(filename, model, categories, limit)
            for filename in task["benchmark_images"]
        ]
        row = {"stage": stage, "model": model, "task": task["id"], "photos": photos}
        with path.open("a", encoding="utf-8") as output:
            output.write(json.dumps(row, ensure_ascii=False) + "\n")
        raw.append(row)
        print(
            f"{stage} {model} задача {task['id']}: "
            + ", ".join(
                f"{p.get('provider') or p.get('status') or '—'} {p['seconds']}с {p.get('error', '')}"
                for p in photos
            ),
            flush=True,
        )

    done = {(row["model"], row["task"]) for row in raw}
    await asyncio.gather(
        *(
            run_task(model, task)
            for model, task in assignments
            if (model, task["id"]) not in done
        )
    )


async def replay_captured_pilot(raw, categories):
    for row in raw:
        for photo in row["photos"]:
            if (
                row["stage"] != "pilot"
                or photo.get("error") != "AssertionError"
                or "content" not in photo
            ):
                continue
            response = {
                "choices": [
                    {
                        "finish_reason": photo["finish_reason"],
                        "message": {"content": photo["content"]},
                    }
                ],
            }
            transport = httpx.MockTransport(
                lambda _: httpx.Response(photo["status"], json=response)
            )
            adapter = OpenAIReceiptExtractor(model_options(row["model"]), transport)
            image = RecognitionImage("image/jpeg", (DATA / photo["image"]).read_bytes())
            photo["replayed_captured_response"] = True
            try:
                parsed = await adapter.extract(image, categories=categories)
                photo["extraction"] = parsed.model_dump(mode="json")
                photo.pop("error")
            except Exception as error:
                photo["error"] = type(error).__name__


def normalize_name(value):
    return " ".join(
        re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", value).casefold())
    )


def quantity(value, unit=None):
    text = unicodedata.normalize("NFKC", value).strip().casefold()
    matched = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*([^\d]*)", text)
    if not matched:
        return text
    number, suffix = matched.groups()
    value = Decimal(number.replace(",", "."))
    suffix = (unit or suffix).strip().replace(".", "")
    if suffix in {"kg", "кг", "kilogram", "kilograms"}:
        return "g", value * 1000
    if suffix in {"g", "г", "gram", "grams"}:
        return "g", value
    if suffix in {"", "шт", "штук", "pc", "pcs", "piece", "pieces", "x", "×"}:
        return "count", value
    return suffix, value


def scored_row(task, raw, categories):
    receipts = [
        receipt
        for photo in raw["photos"]
        if "extraction" in photo
        for receipt in PhotoExtraction.model_validate(photo["extraction"]).receipts
    ]
    complete = all("extraction" in photo for photo in raw["photos"])
    positions = [item for receipt in receipts for item in receipt.positions]
    source_currency = task["receipt_currency"]
    totals = Counter()
    for receipt in receipts:
        totals[receipt.currency] += receipt.total

    category_by_id = {category.id: category.path for category in categories}
    gold = [
        (
            (
                item["category"],
                quantity(item["quantity"], item["unit"]),
                Decimal(item["amount"]),
            ),
            normalize_name(item["name"]),
        )
        for item in task["items"]
    ]
    actual = [
        (
            (
                category_by_id.get(item.category_id, "?"),
                quantity(item.quantity),
                item.amount,
            ),
            normalize_name(item.name),
        )
        for item in positions
    ]
    gold_lines = Counter(fields for fields, _ in gold)
    actual_lines = Counter(fields for fields, _ in actual)
    names = (Counter(gold) & Counter(actual)).total()
    gold_currencies = {source_currency: Decimal(task["receipt_total"])}
    receipt_dates = sorted(str(receipt.occurred_at or "") for receipt in receipts)
    gold_dates = task.get("receipt_dates")
    return {
        "model": raw["model"],
        "task": task["id"],
        "stage": raw["stage"],
        "complete": complete,
        "totals": dict(totals),
        "exact_total": complete and dict(totals) == gold_currencies,
        "receipt_dates": receipt_dates,
        "exact_dates": complete
        and receipt_dates == sorted(day or "" for day in gold_dates)
        if gold_dates is not None
        else None,
        "gold_lines": len(gold),
        "gold_groups": len(task["groups"]),
        "model_lines": len(actual),
        "exact_lines": (gold_lines & actual_lines).total(),
        "exact_price_qty": (
            Counter((q, a) for (_, q, a), _ in gold)
            & Counter((q, a) for (_, q, a), _ in actual)
        ).total(),
        "exact_normalized_names": names,
        "missing": list((gold_lines - actual_lines).elements()),
        "unexpected": list((actual_lines - gold_lines).elements()),
        "conversion": convert(task, receipts, categories, complete),
    }


def convert(task, receipts, categories, complete):
    if not complete:
        return None

    wallet = Currency(
        id=stable_id(task["wallet_currency"]),
        code=task["wallet_currency"],
        name=task["wallet_currency"],
        decimal_places=0 if task["wallet_currency"] == "VND" else 2,
    )
    topup_currency = Currency(
        id=stable_id("RUB"), code="RUB", name="RUB", decimal_places=2
    )
    wallet_amount = Decimal(task["wallet_total"])
    equivalent_amount = Decimal("900.01")
    data = ExpensePreviewJobInput(
        request=ExpensePreviewJobRequest(
            wallet_id=stable_id("wallet"),
            wallet_amount=wallet_amount,
            auto_topup_amount=equivalent_amount,
        ),
        context=ExpensePreviewContext(
            wallet, topup_currency, categories, stable_id("topup")
        ),
        images=(),
    )
    try:
        preview = build_receipt_preview(data, receipts)
    except Exception as error:
        return {"error": type(error).__name__}
    amounts = Counter()
    topups = Counter()
    category_by_id = {category.id: category.path for category in categories}
    for block in preview.blocks:
        for item in block.items:
            amounts[category_by_id[item.category_id]] += item.amount
            topups[category_by_id[item.category_id]] += (
                item.auto_topup_amount or Decimal(0)
            )
    manual = any(block.needs_wallet_amount for block in preview.blocks)
    expected_groups = {
        group["category"]: Decimal(group["wallet_amount"]) for group in task["groups"]
    }
    return {
        "expected_wallet": wallet_amount,
        "expected_equivalent": equivalent_amount,
        "wallet_total": amounts.total(),
        "equivalent_total": topups.total(),
        "wallet_exact": not manual and amounts.total() == wallet_amount,
        "equivalent_exact": not manual and topups.total() == equivalent_amount,
        "manual_amounts": manual,
        "groups_exact": sum(
            amounts.get(category) == amount
            for category, amount in expected_groups.items()
        ),
        "groups_expected": len(expected_groups),
        "wallet_by_category": dict(amounts),
        "equivalent_by_category": dict(topups),
        "warnings": preview.warnings,
    }


def summarize(raw, metrics, models):
    summary = {}
    for model in models:
        rows = [row for row in metrics if row["model"] == model]
        photos = [
            photo for row in raw if row["model"] == model for photo in row["photos"]
        ]
        hits = sum(row["exact_lines"] for row in rows)
        reference = sum(row["gold_lines"] for row in rows)
        observed = sum(row["model_lines"] for row in rows)
        costs = [
            Decimal(str(photo["usage"]["cost"]))
            for photo in photos
            if photo.get("usage", {}).get("cost") is not None
        ]
        latencies = [photo["seconds"] for photo in photos]
        summary[model] = {
            "tasks": len(rows),
            "complete_tasks": sum(row["complete"] for row in rows),
            "exact_totals": sum(row["exact_total"] for row in rows),
            "exact_lines": hits,
            "gold_lines": reference,
            "model_lines": observed,
            "line_f1": float(Decimal(2 * hits) / (reference + observed))
            if reference + observed
            else 0,
            "line_precision": hits / observed if observed else 0,
            "line_recall": hits / reference if reference else 0,
            "exact_price_qty": sum(row["exact_price_qty"] for row in rows),
            "exact_normalized_names": sum(
                row["exact_normalized_names"] for row in rows
            ),
            "exact_dates": sum(row["exact_dates"] is True for row in rows),
            "gold_dates": sum(row["exact_dates"] is not None for row in rows),
            "wallet_exact": sum(
                bool((row["conversion"] or {}).get("wallet_exact")) for row in rows
            ),
            "equivalent_exact": sum(
                bool((row["conversion"] or {}).get("equivalent_exact")) for row in rows
            ),
            "exact_wallet_groups": sum(
                (row["conversion"] or {}).get("groups_exact", 0) for row in rows
            ),
            "wallet_groups": sum(row["gold_groups"] for row in rows),
            "cost_usd": sum(costs, Decimal(0)),
            "cost_samples": len(costs),
            "photo_calls": len(photos),
            "latency_median_s": statistics.median(latencies) if latencies else None,
            "latency_max_s": max(latencies) if latencies else None,
        }
    return summary


def reference_conversions(tasks, categories):
    category_by_name = {category.path: category.id for category in categories}
    return [
        {
            "task": task["id"],
            **convert(
                task,
                PhotoExtraction.model_validate(
                    {
                        "receipts": [
                            {
                                "currency": task["receipt_currency"],
                                "occurred_at": None,
                                "total": task["receipt_total"],
                                "positions": [
                                    {
                                        "name": item["name"],
                                        "quantity": " ".join(
                                            part
                                            for part in (item["quantity"], item["unit"])
                                            if part
                                        ),
                                        "category_id": category_by_name[
                                            item["category"]
                                        ],
                                        "amount": item["amount"],
                                    }
                                    for item in task["items"]
                                ],
                            }
                        ]
                    }
                ).receipts,
                categories,
                True,
            ),
        }
        for task in tasks
        if task["benchmark_images"]
    ]


def independent_allocation(total, weights, places=2):
    scale = 10**places
    ratios = [Fraction(weight) / Fraction(sum(weights)) for weight in weights]
    quotas = [int(total * scale) * ratio for ratio in ratios]
    units = [int(quota) for quota in quotas]
    tokens = int(total * scale) - sum(units)
    priorities = sorted(
        range(len(weights)), key=lambda index: (-(quotas[index] - units[index]), index)
    )
    for index in priorities[:tokens]:
        units[index] += 1
    return [Decimal(value) / scale for value in units]


def verify_conversion(cases, reference_rows, categories):
    ordered = {category.path: category.id for category in categories}
    checks = []
    for task in cases:
        if not task["benchmark_images"]:
            continue
        row = next(item for item in reference_rows if item["task"] == task["id"])
        wallet = Decimal(task["wallet_total"])
        equivalent = Decimal("900.01")
        names = list(dict.fromkeys(item["category"] for item in task["items"]))
        weights = [
            sum(
                Decimal(item["amount"])
                for item in task["items"]
                if item["category"] == name
            )
            for name in names
        ]
        shares = independent_allocation(
            wallet, weights, 0 if task["wallet_currency"] == "VND" else 2
        )
        topup_shares = independent_allocation(equivalent, shares)
        checks.append(
            {
                "task": task["id"],
                "wallet_distribution_matches_independent": dict(
                    zip(names, shares, strict=True)
                )
                == row.get("wallet_by_category"),
                "equivalent_distribution_matches_independent": dict(
                    zip(names, topup_shares, strict=True)
                )
                == row.get("equivalent_by_category"),
            }
        )

    test_names = list(ordered)[:3]
    receipt = {
        "currency": "VND",
        "occurred_at": "2026-11-01",
        "total": "3",
        "positions": [
            {
                "name": label,
                "quantity": "1",
                "amount": "1",
                "category_id": ordered[label],
            }
            for label in test_names
        ],
    }
    same = PhotoExtraction.model_validate({"receipts": [receipt]}).receipts
    mixed = PhotoExtraction.model_validate(
        {
            "receipts": [
                receipt,
                {**receipt, "currency": "CNY", "occurred_at": "2026-11-02"},
            ]
        }
    ).receipts
    sample = {
        "wallet_currency": "USDT",
        "wallet_total": "0.02",
        "groups": [],
    }
    same_preview = convert(sample, same, categories, True)
    mixed_preview = convert(sample, mixed, categories, True)
    wallet_units = same_preview["wallet_by_category"]
    return {
        "reference_checks": checks,
        "stable_tie_from_order": [wallet_units.get(name) for name in test_names]
        == [Decimal("0.01"), Decimal("0.01"), Decimal(0)],
        "rounding_wallet_total": same_preview["wallet_exact"],
        "rounding_equivalent_total": same_preview["equivalent_exact"],
        "rounding_equivalent_by_category": same_preview["equivalent_by_category"],
        "mixed_currency_requires_manual": mixed_preview["manual_amounts"]
        and mixed_preview["wallet_total"] == 0
        and mixed_preview["equivalent_total"] == 0,
    }


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


async def main(execute, stage):
    tasks = sorted(
        read_json(DATA / "reference.json")["tasks"], key=lambda task: task["id"]
    )
    task_by_id = {task["id"]: task for task in tasks}
    with_photo = [task for task in tasks if task["benchmark_images"]]
    pilot = random.Random(SEED).sample(with_photo, 3)
    pilot_ids = {task["id"] for task in pilot}
    holdout = [task for task in with_photo if task["id"] not in pilot_ids]
    classification = sorted(
        {item["category"] for task in with_photo for item in task["items"]}
    )
    categories = tuple(
        RecognitionCategory(stable_id(name), name) for name in classification
    )
    raw_path = DIRECTORY / "raw.jsonl"
    raw = (
        [json.loads(line) for line in raw_path.read_text(encoding="utf-8").splitlines()]
        if raw_path.exists()
        else []
    )

    if execute:
        url = urlsplit(str(settings.ai_expense_base_url))
        if not settings.ai_expense_api_key.get_secret_value().strip():
            raise SystemExit("Ключ OpenRouter отсутствует.")
        if (url.scheme, url.hostname) != ("https", "openrouter.ai"):
            raise SystemExit("Для платного прогона нужен HTTPS URL OpenRouter.")
        limit = asyncio.Semaphore(3)
        if stage in {"pilot", "all"}:
            await run_stage(
                "pilot",
                [(model, task) for model in MODELS for task in pilot],
                categories,
                raw,
                raw_path,
                limit,
            )

    await replay_captured_pilot(raw, categories)
    pilot_raw = [row for row in raw if row["stage"] == "pilot"]
    pilot_metrics = [
        scored_row(task_by_id[row["task"]], row, categories) for row in pilot_raw
    ]
    pilot_summary = summarize(pilot_raw, pilot_metrics, MODELS)
    ranking = sorted(
        MODELS,
        key=lambda model: (
            -pilot_summary[model]["line_f1"],
            -pilot_summary[model]["exact_totals"],
            model,
        ),
    )
    leaders = ranking[:3]
    if execute and stage in {"holdout", "all"}:
        if len(pilot_raw) != len(MODELS) * len(pilot):
            raise SystemExit("Сначала необходимо завершить пилотный этап.")
        await run_stage(
            "holdout",
            [(model, task) for model in leaders for task in holdout],
            categories,
            raw,
            raw_path,
            limit,
        )

    holdout_raw = [row for row in raw if row["stage"] == "holdout"]
    holdout_metrics = [
        scored_row(task_by_id[row["task"]], row, categories) for row in holdout_raw
    ]
    # Исходные ответы сортируем для стабильного сравнения независимо от порядка завершения запросов.
    if execute:
        with raw_path.open("w", encoding="utf-8") as output:
            for row in sorted(
                raw,
                key=lambda row: (row["stage"] != "pilot", row["model"], row["task"]),
            ):
                output.write(json.dumps(row, ensure_ascii=False) + "\n")
    reference_rows = reference_conversions(tasks, categories)
    write_json(
        DIRECTORY / "metrics.json",
        {
            "seed": SEED,
            "pilot_tasks": [task["id"] for task in pilot],
            "holdout_tasks": [
                task["id"] for task in tasks if task["id"] not in pilot_ids
            ],
            "missing_photos": [
                task["id"] for task in tasks if not task["benchmark_images"]
            ],
            "categories": classification,
            "settings": {
                "temperature": settings.ai_expense_temperature,
                "timeout_seconds": settings.ai_expense_timeout,
                "max_output_tokens": settings.ai_expense_max_output_tokens,
                "max_image_bytes": settings.ai_expense_provider_image_bytes,
                "max_response_bytes": settings.ai_expense_max_response_bytes,
            },
            "adapter_sha256": sha256(
                DATA.parents[2] / "backend/src/utils/openai_receipt_extractor.py"
            ),
            "reference_sha256": sha256(DATA / "reference.json"),
            "photo_sha256": {
                filename: sha256(DATA / filename)
                for task in with_photo
                for filename in task["benchmark_images"]
            },
            "pilot_ranking": ranking,
            "pilot": pilot_summary,
            "holdout": summarize(holdout_raw, holdout_metrics, leaders),
            "details": sorted(
                pilot_metrics + holdout_metrics,
                key=lambda row: (row["stage"] != "pilot", row["model"], row["task"]),
            ),
            "reference_conversions": reference_rows,
            "conversion_checks": verify_conversion(tasks, reference_rows, categories),
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Выполнить платные запросы. Без флага пересчитать метрики.",
    )
    parser.add_argument("--stage", choices=("pilot", "holdout", "all"), default="all")
    arguments = parser.parse_args()
    asyncio.run(main(arguments.execute, arguments.stage))
