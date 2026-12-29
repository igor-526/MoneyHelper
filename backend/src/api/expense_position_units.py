from fastapi import APIRouter

from core.schemas.api import ExpensePositionUnitOut
from depends.services import ExpensePositionUnitServiceDep

router = APIRouter(prefix="/api/expense-position-units", tags=["Expense position units"])


@router.get("")
async def list_expense_position_units(service: ExpensePositionUnitServiceDep) -> list[ExpensePositionUnitOut]:
    return await service.list_units()
