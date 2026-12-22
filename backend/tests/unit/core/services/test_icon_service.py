import json
from uuid import UUID

from core.services import IconService
from seeds import SEED_DEFINITIONS
from tests.fakes import InMemoryIconRepository

EXPECTED_ICONS = {
    "activity",
    "banknote",
    "bitcoin",
    "briefcase",
    "bus",
    "calendar-clock",
    "calendar-days",
    "car",
    "coins",
    "credit-card",
    "cup-soda",
    "ellipsis",
    "film",
    "gamepad-2",
    "gift",
    "graduation-cap",
    "heart-pulse",
    "house",
    "landmark",
    "laptop",
    "map-pin",
    "party-popper",
    "piggy-bank",
    "plane",
    "shirt",
    "shopping-bag",
    "shopping-cart",
    "smartphone",
    "sparkles",
    "trending-down",
    "trending-up",
    "utensils",
    "wallet",
    "wine",
    "zap",
}

UI_ICONS = {"settings", "sun", "moon", "log-out", "download", "share", "wifi-off"}


def test_icon_seed_has_explicit_unique_identifiers() -> None:
    source = next(definition.source for definition in SEED_DEFINITIONS if definition.source.path.name == "icons.json")
    rows = json.loads(source.path.read_text(encoding="utf-8"))
    identifiers = {UUID(row["id"]) for row in rows}
    assert len(identifiers) == len(rows) == len(EXPECTED_ICONS)
    assert all(identifier.version == 4 for identifier in identifiers)
    assert {row["name"] for row in rows} == EXPECTED_ICONS


async def test_list_icon_names_is_sorted_without_duplicates() -> None:
    names = await IconService(InMemoryIconRepository()).list_icon_names()
    assert UI_ICONS.isdisjoint(names)

    assert names == sorted(EXPECTED_ICONS)
    assert len(names) == len(set(names))
