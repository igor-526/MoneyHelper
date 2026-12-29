import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, JSONB

revision = "20261229_0028"
down_revision = "20261228_0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "expense_position_units",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("code", sa.String(32), nullable=False, unique=True),
        sa.Column("label", sa.String(100), nullable=False),
        sa.Column("aliases", ARRAY(sa.String()), nullable=False),
        sa.Column("base_code", sa.String(32), sa.ForeignKey("expense_position_units.code"), nullable=False),
        sa.Column("factor", sa.Numeric(), nullable=False),
        sa.CheckConstraint(
            "factor > 0 AND factor < 'Infinity'::numeric", name="expense_position_units_positive_factor"
        ),
    )
    op.add_column("expense_preview_jobs", sa.Column("job_type", sa.String(5), server_default="photo", nullable=False))
    op.create_check_constraint("expense_preview_job_type", "expense_preview_jobs", "job_type IN ('photo', 'qr')")
    op.add_column("expense_preview_jobs", sa.Column("queued_at", sa.DateTime(timezone=True)))
    op.execute(
        """UPDATE expense_preview_jobs SET queued_at = CASE
        WHEN refine_comment IS NOT NULL THEN COALESCE(refine_requested_at, created_at)
        ELSE created_at END"""
    )
    op.alter_column("expense_preview_jobs", "queued_at", nullable=False, server_default=sa.func.now())
    op.add_column("expense_preview_job_inputs", sa.Column("extracted", JSONB))


def downgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM expense_preview_jobs WHERE job_type = 'qr') THEN
                RAISE EXCEPTION 'Удалите QR-задания перед откатом миграции';
            END IF;
        END $$;
    """)
    op.drop_column("expense_preview_job_inputs", "extracted")
    op.drop_column("expense_preview_jobs", "queued_at")
    op.drop_constraint(op.f("expense_preview_job_type"), "expense_preview_jobs", type_="check")
    op.drop_column("expense_preview_jobs", "job_type")
    op.drop_table("expense_position_units")
