from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from api.analytics import router as analytics_router
from api.auth import router as auth_router
from api.categories import router as categories_router
from api.currencies import router as currencies_router
from api.errors import register_error_handlers
from api.exchange_rates import router as exchange_rates_router
from api.expense_position_units import router as expense_position_units_router
from api.expense_preview import router as expense_preview_router
from api.files import router as files_router
from api.fixed_rates import router as fixed_rates_router
from api.icons import router as icons_router
from api.product_groups import router as product_groups_router
from api.products import router as products_router
from api.tags import router as tags_router
from api.topups import router as topups_router
from api.transactions import router as transactions_router
from api.wallet_rates import wallet_rates_router
from api.wallets import router as wallets_router
from api.workspaces import router as workspaces_router
from middlewares import FileUploadLimitMiddleware, OriginCheckMiddleware, UnhandledErrorMiddleware, configure_cors
from seeds import SEED_DEFINITIONS
from settings import settings
from utils.configure_sentry import configure_sentry
from utils.database import close_database, engine
from utils.seeding import run_seeding

configure_sentry()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
    if settings.seeding_enabled:
        await run_seeding(engine, SEED_DEFINITIONS)
    yield
    await close_database()


def create_app() -> FastAPI:
    application = FastAPI(title=settings.app_title, debug=settings.debug, lifespan=lifespan)

    @application.get("/health", tags=["Health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    application.include_router(analytics_router)
    application.include_router(auth_router)
    application.include_router(categories_router)
    application.include_router(currencies_router)
    application.include_router(exchange_rates_router)
    application.include_router(expense_preview_router)
    application.include_router(expense_position_units_router)
    application.include_router(files_router)
    application.include_router(fixed_rates_router)
    application.include_router(icons_router)
    application.include_router(product_groups_router)
    application.include_router(products_router)
    application.include_router(tags_router)
    application.include_router(topups_router)
    application.include_router(transactions_router)
    application.include_router(wallet_rates_router)
    application.include_router(wallets_router)
    application.include_router(workspaces_router)

    register_error_handlers(application)
    # Порядок важен: последний добавленный middleware — самый внешний. Обработчик 500 и проверка Origin
    # должны быть внутри CORS, иначе их ответы не получат CORS-заголовков.
    application.add_middleware(FileUploadLimitMiddleware, max_file_bytes=settings.file_max_bytes)
    application.add_middleware(UnhandledErrorMiddleware)
    application.add_middleware(OriginCheckMiddleware, allowed_origins=settings.cors_origins)
    configure_cors(application, settings.cors_origins)
    return application


app = create_app()
