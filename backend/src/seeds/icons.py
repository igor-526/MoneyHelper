from pathlib import Path

from core.entities import Icon
from depends.repositories import get_icon_repository
from utils.seeding import SeedDefinition, SeedSource

ICON_SEED_SOURCE = SeedSource(path=Path(__file__).parent / "icons.json", parse_row=Icon.model_validate)

ICON_SEED_DEFINITION = SeedDefinition(source=ICON_SEED_SOURCE, repository_factory=get_icon_repository)
