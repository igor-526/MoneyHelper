from urllib.parse import urlsplit

import sentry_sdk
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration
from sentry_sdk.types import Event, Hint

from settings import settings


def _scrub_expense_preview(event: Event, _: Hint) -> Event:
    request = event.get("request", {})
    path = urlsplit(str(request.get("url", ""))).path
    transaction = event.get("transaction") or ""
    if not path.endswith("/transactions/ai/preview") and not transaction.endswith("/transactions/ai/preview"):
        return event

    request.pop("data", None)
    for exception in event.get("exception", {}).get("values", []):
        exception.pop("value", None)
        for frame in exception.get("stacktrace", {}).get("frames", []):
            frame.pop("vars", None)
    for thread in event.get("threads", {}).get("values", []):
        for frame in thread.get("stacktrace", {}).get("frames", []):
            frame.pop("vars", None)
    return event


def configure_sentry() -> None:
    if not settings.sentry_enabled:
        return

    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.sentry_environment,
        release=settings.sentry_release,
        traces_sample_rate=settings.sentry_traces_sample_rate,
        send_default_pii=False,
        before_send=_scrub_expense_preview,
        before_send_transaction=_scrub_expense_preview,
        integrations=[FastApiIntegration(), SqlalchemyIntegration()],
    )
