from core.entities import EXPENSE_POSITION_UNIT_SEED, ExpensePositionUnitEntry
from depends.repositories import get_expense_position_unit_repository
from utils.seeding import SeedDefinition, SeedSource

EXPENSE_POSITION_UNIT_SEED_DEFINITION = SeedDefinition(
    source=SeedSource(path=EXPENSE_POSITION_UNIT_SEED, parse_row=ExpensePositionUnitEntry.model_validate),
    repository_factory=get_expense_position_unit_repository,
)
