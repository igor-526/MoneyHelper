from datetime import UTC, datetime
from uuid import uuid4

from core.entities import Entity, TimestampMixin


def test_default_ids_are_unique_uuid4() -> None:
    identifiers = {Entity().id for _ in range(50)}
    assert len(identifiers) == 50
    assert all(identifier.version == 4 for identifier in identifiers)


def test_creation_time_is_current_utc() -> None:
    before = datetime.now(UTC)
    timestamp = TimestampMixin()
    assert timestamp.created_at.tzinfo is UTC
    assert before <= timestamp.created_at <= datetime.now(UTC)
    assert timestamp.updated_at is None


def test_explicit_values_are_preserved() -> None:
    identifier = uuid4()
    created_at = datetime(2025, 1, 1, tzinfo=UTC)
    assert Entity(id=identifier).id == identifier
    assert TimestampMixin(created_at=created_at).created_at == created_at
