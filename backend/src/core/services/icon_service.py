from core.protocols.repositories import IconRepositoryProtocol

UNKNOWN_ICON_MESSAGE = "Неизвестная иконка"


class IconService:
    def __init__(self, icons: IconRepositoryProtocol) -> None:
        self._icons = icons

    async def list_icon_names(self) -> list[str]:
        return await self._icons.list_names()
