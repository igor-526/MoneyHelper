from sqlalchemy import Column, ForeignKey, String, Table
from sqlalchemy.dialects.postgresql import ARRAY, UUID

from utils.basemodel import metadata

expense_batch_requests = Table(
    "expense_batch_requests",
    metadata,
    Column("workspace_id", UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True),
    Column("idempotency_key", UUID(as_uuid=True), primary_key=True),
    Column("fingerprint", String(64), nullable=False),
    Column("expense_ids", ARRAY(UUID(as_uuid=True)), nullable=True),
)
