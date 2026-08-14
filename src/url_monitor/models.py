"""Persistence models for monitors and their check results."""

from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from url_monitor.database import Base


def utc_now() -> datetime:
    return datetime.now(UTC)


class CheckStatus(StrEnum):
    """Operational status produced by an HTTP check."""

    UP = "UP"
    DOWN = "DOWN"


class ErrorType(StrEnum):
    """Allowed failure categories when no HTTP response was received."""

    TIMEOUT = "TIMEOUT"
    CONNECTION_ERROR = "CONNECTION_ERROR"
    DNS_ERROR = "DNS_ERROR"
    TLS_ERROR = "TLS_ERROR"
    NETWORK_ERROR = "NETWORK_ERROR"


class Monitor(Base):
    """A public HTTP(S) endpoint to be checked."""

    __tablename__ = "monitors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    url: Mapped[str] = mapped_column(String(2083), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    check_results: Mapped[list[CheckResult]] = relationship(
        back_populates="monitor",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class CheckResult(Base):
    """Persisted outcome of one manual monitor check."""

    __tablename__ = "check_results"
    __table_args__ = (
        CheckConstraint("latency_ms >= 0", name="ck_check_results_latency_ms"),
        CheckConstraint(
            "status IN ('UP', 'DOWN')",
            name="ck_check_results_status",
        ),
        CheckConstraint(
            "error_type IS NULL OR error_type IN "
            "('TIMEOUT', 'CONNECTION_ERROR', 'DNS_ERROR', "
            "'TLS_ERROR', 'NETWORK_ERROR')",
            name="ck_check_results_error_type",
        ),
        Index(
            "ix_check_results_monitor_id_checked_at",
            "monitor_id",
            "checked_at",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    monitor_id: Mapped[int] = mapped_column(
        ForeignKey("monitors.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[CheckStatus] = mapped_column(
        Enum(
            CheckStatus,
            name="check_status",
            native_enum=False,
            create_constraint=False,
        ),
        nullable=False,
    )
    status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    error_type: Mapped[ErrorType | None] = mapped_column(
        Enum(
            ErrorType,
            name="check_error_type",
            native_enum=False,
            create_constraint=False,
        ),
        nullable=True,
    )
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    monitor: Mapped[Monitor] = relationship(back_populates="check_results")
