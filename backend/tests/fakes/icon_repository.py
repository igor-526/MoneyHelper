import json
from collections.abc import Iterable
from pathlib import Path

_ICON_SEED = Path(__file__).resolve().parents[2] / "src" / "seeds" / "icons.json"


class InMemoryIconRepository:
    def __init__(self, names: Iterable[str] | None = None) -> None:
        if names is None:
            names = [icon["name"] for icon in json.loads(_ICON_SEED.read_text(encoding="utf-8"))]
        self._names = frozenset(names)

    async def list_names(self) -> list[str]:
        return sorted(self._names)

    async def exists(self, name: str) -> bool:
        return name in self._names
