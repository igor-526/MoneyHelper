from typing import Any

from utils.seeding import SeedDefinition

from .currencies import CURRENCY_SEED_DEFINITION
from .icons import ICON_SEED_DEFINITION

SEED_DEFINITIONS: list[SeedDefinition[Any]] = [CURRENCY_SEED_DEFINITION, ICON_SEED_DEFINITION]

__all__ = ["SEED_DEFINITIONS"]
