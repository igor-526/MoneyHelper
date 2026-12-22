import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "20261221_0024"
down_revision = "20261210_0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "icons",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(length=50), nullable=False, unique=True),
    )


def downgrade() -> None:
    op.drop_table("icons")
