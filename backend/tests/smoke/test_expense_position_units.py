from typing import cast

import pytest
from fastapi import FastAPI

from core.entities import ExpensePositionUnitEntry
from depends.repositories import get_expense_position_unit_repository
from tests.api.test_transactions import make_client

pytestmark = pytest.mark.smoke


def test_units_are_public_and_return_exact_string_factors() -> None:
    class Catalog:
        async def list_units(self) -> list[ExpensePositionUnitEntry]:
            return [
                ExpensePositionUnitEntry.model_validate(
                    {
                        "code": "гал",
                        "label": "галлон",
                        "aliases": ["галл"],
                        "base_code": "л",
                        "factor": "3.785411784",
                    }
                )
            ]

    client, _ = make_client(authenticated=False)
    cast(FastAPI, client.app).dependency_overrides[get_expense_position_unit_repository] = Catalog
    response = client.get("/api/expense-position-units")
    assert response.status_code == 200
    assert response.json() == [
        {"code": "гал", "label": "галлон", "aliases": ["галл"], "base_code": "л", "factor": "3.785411784"}
    ]
