from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    PrimaryKeyConstraint,
    String,
    Table,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID

from utils.basemodel import metadata

files = Table(
    "files",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("workspace_id", UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True),
    Column("original_filename", String(255), nullable=False),
    Column("stored_filename", String(255), nullable=False),
    Column("storage_key", String(512), nullable=False),
    Column("content_type", String(128), nullable=False),
    Column("size_bytes", BigInteger, nullable=False),
    Column("image_width", Integer, nullable=True),
    Column("image_height", Integer, nullable=True),
    Column("is_animated", Boolean, nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("workspace_id", "stored_filename", name="uq_files_workspace_stored_filename"),
    UniqueConstraint("storage_key", name="uq_files_storage_key"),
    CheckConstraint("size_bytes > 0", name="ck_files_size_bytes_positive"),
    CheckConstraint(
        "(image_width IS NULL AND image_height IS NULL) OR (image_width > 0 AND image_height > 0)",
        name="ck_files_image_dimensions",
    ),
    Index("ix_files_workspace_id", "workspace_id"),
)

transaction_files = Table(
    "transaction_files",
    metadata,
    Column("transaction_id", UUID(as_uuid=True), ForeignKey("transactions.id", ondelete="CASCADE"), nullable=False),
    Column("file_id", UUID(as_uuid=True), ForeignKey("files.id", ondelete="RESTRICT"), nullable=False),
    Column("position", Integer, nullable=False, server_default="0"),
    PrimaryKeyConstraint("transaction_id", "file_id", name="pk_transaction_files"),
    CheckConstraint("position >= 0", name="ck_transaction_files_position_non_negative"),
    Index("ix_transaction_files_file_id", "file_id"),
)
