"""create monitors and check results

Revision ID: f1ebd353850a
Revises:
Create Date: 2026-08-14 13:54:46.539873
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f1ebd353850a"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply the migration."""
    op.create_table(
        "monitors",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("url", sa.String(length=2083), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "check_results",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("monitor_id", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "UP",
                "DOWN",
                name="check_status",
                native_enum=False,
                create_constraint=False,
            ),
            nullable=False,
        ),
        sa.Column("status_code", sa.Integer(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column(
            "error_type",
            sa.Enum(
                "TIMEOUT",
                "CONNECTION_ERROR",
                "DNS_ERROR",
                "TLS_ERROR",
                "NETWORK_ERROR",
                name="check_error_type",
                native_enum=False,
                create_constraint=False,
            ),
            nullable=True,
        ),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "error_type IS NULL OR error_type IN ('TIMEOUT', 'CONNECTION_ERROR', "
            "'DNS_ERROR', 'TLS_ERROR', 'NETWORK_ERROR')",
            name="ck_check_results_error_type",
        ),
        sa.CheckConstraint("latency_ms >= 0", name="ck_check_results_latency_ms"),
        sa.CheckConstraint(
            "status IN ('UP', 'DOWN')",
            name="ck_check_results_status",
        ),
        sa.ForeignKeyConstraint(["monitor_id"], ["monitors.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_check_results_monitor_id_checked_at",
        "check_results",
        ["monitor_id", "checked_at"],
        unique=False,
    )


def downgrade() -> None:
    """Revert the migration."""
    op.drop_index("ix_check_results_monitor_id_checked_at", table_name="check_results")
    op.drop_table("check_results")
    op.drop_table("monitors")
