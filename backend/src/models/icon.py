from sqlalchemy import Column, String, Table
from sqlalchemy.dialects.postgresql import UUID

from utils.basemodel import metadata

icons = Table(
    "icons",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("name", String(50), nullable=False, unique=True),
)
