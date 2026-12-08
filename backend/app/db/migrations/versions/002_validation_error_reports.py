"""Add validation_error_reports table for paginated & downloadable CSV error reports.

Revision ID: 002_validation_error_reports
Revises: 001_initial_mvp
Create Date: 2026-12-08
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "002_validation_error_reports"
down_revision: Union[str, Sequence[str], None] = "001_initial_mvp"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create validation_error_reports table, constraints, and cleanup indexes."""
    op.create_table(
        "validation_error_reports",
        sa.Column("report_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("dataset_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("source_type", sa.String(length=16), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("validation_status", sa.String(length=16), nullable=False),
        sa.Column(
            "validation_incomplete",
            sa.Boolean(),
            server_default=sa.text("FALSE"),
            nullable=False,
        ),
        sa.Column("incomplete_reason", sa.Text(), nullable=True),
        sa.Column("total_errors", sa.Integer(), nullable=False),
        sa.Column("affected_rows", sa.Integer(), nullable=False),
        sa.Column(
            "compressed_size_bytes",
            sa.BigInteger(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("blob_key", sa.String(length=512), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'active'"),
            nullable=False,
        ),
        sa.Column(
            "retry_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "source_type IN ('builtin', 'upload')",
            name=op.f("ck_validation_error_reports_source_type"),
        ),
        sa.CheckConstraint(
            "length(btrim(display_name)) BETWEEN 1 AND 255",
            name=op.f("ck_validation_error_reports_display_name_length"),
        ),
        sa.CheckConstraint(
            "validation_status IN ('PASS', 'WARN', 'FAIL')",
            name=op.f("ck_validation_error_reports_validation_status"),
        ),
        sa.CheckConstraint(
            "total_errors >= 0",
            name=op.f("ck_validation_error_reports_total_errors_nonnegative"),
        ),
        sa.CheckConstraint(
            "affected_rows >= 0",
            name=op.f("ck_validation_error_reports_affected_rows_nonnegative"),
        ),
        sa.CheckConstraint(
            "compressed_size_bytes >= 0",
            name=op.f("ck_validation_error_reports_compressed_size_nonnegative"),
        ),
        sa.CheckConstraint(
            "status IN ('active', 'pending_delete', 'delete_failed')",
            name=op.f("ck_validation_error_reports_status"),
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["dataset_sessions.dataset_id"],
            name=op.f("fk_validation_error_reports_dataset_id_dataset_sessions"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["owner_user_id"],
            ["users.id"],
            name=op.f("fk_validation_error_reports_owner_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("report_id", name=op.f("pk_validation_error_reports")),
    )
    op.create_index(
        "idx_val_reports_owner_status",
        "validation_error_reports",
        ["owner_user_id", "status", "created_at"],
        unique=False,
    )
    op.create_index(
        "idx_val_reports_cleanup",
        "validation_error_reports",
        ["status", "expires_at", "next_retry_at"],
        unique=False,
    )


def downgrade() -> None:
    """Drop validation_error_reports table and its indexes."""
    op.drop_index("idx_val_reports_cleanup", table_name="validation_error_reports")
    op.drop_index("idx_val_reports_owner_status", table_name="validation_error_reports")
    op.drop_table("validation_error_reports")
