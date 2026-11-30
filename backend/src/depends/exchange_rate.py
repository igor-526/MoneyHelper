from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.services.exchange_rate import ExchangeRateService
from repositories.exchange_rate import ExchangeRateRepository
from utils.database import get_session


def get_exchange_rate_service(session: Annotated[AsyncSession, Depends(get_session)]) -> ExchangeRateService:
    return ExchangeRateService(ExchangeRateRepository(session))
