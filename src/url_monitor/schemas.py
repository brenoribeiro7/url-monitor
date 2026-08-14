"""API request and response schemas."""

from datetime import UTC, datetime
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import (
    AnyHttpUrl,
    BaseModel,
    ConfigDict,
    StringConstraints,
    field_validator,
)

from url_monitor.models import CheckStatus, ErrorType
from url_monitor.url_security import validate_registration_url

MonitorName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
]


def as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


class MonitorCreate(BaseModel):
    """Payload accepted when registering a monitor."""

    name: MonitorName
    url: AnyHttpUrl

    @field_validator("url", mode="before")
    @classmethod
    def reject_userinfo_syntax(cls, value: object) -> object:
        parsed = urlsplit(str(value))
        if parsed.scheme.casefold() in {"http", "https"} and not parsed.netloc:
            raise ValueError("URL host is required")
        if parsed.username is not None or parsed.password is not None:
            raise ValueError("URL credentials are not allowed")
        return value

    _validate_url = field_validator("url")(validate_registration_url)


class MonitorRead(BaseModel):
    """Public monitor representation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    url: str
    created_at: datetime

    _normalize_created_at = field_validator("created_at")(as_utc)


class CheckResultRead(BaseModel):
    """Public representation of a persisted check outcome."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    monitor_id: int
    status: CheckStatus
    status_code: int | None
    latency_ms: int
    error_type: ErrorType | None
    checked_at: datetime

    _normalize_checked_at = field_validator("checked_at")(as_utc)
