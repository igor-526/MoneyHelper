from typing import Annotated

from fastapi import Depends

from core.protocols import TagReader
from core.services.tag import TagService
from depends.transaction import get_transaction_repository


def get_tag_service(tags: Annotated[TagReader, Depends(get_transaction_repository)]) -> TagService:
    return TagService(tags)
