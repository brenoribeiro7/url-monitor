"""HTTP routes for monitors and manual checks."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from url_monitor.database import get_session
from url_monitor.models import CheckResult, Monitor
from url_monitor.schemas import CheckResultRead, MonitorCreate, MonitorRead
from url_monitor.services.checks import UnsafeDestinationError, execute_check

router = APIRouter(prefix="/api/v1/monitors", tags=["monitors"])
SessionDependency = Annotated[Session, Depends(get_session)]


def _monitor_or_404(session: Session, monitor_id: int) -> Monitor:
    monitor = session.get(Monitor, monitor_id)
    if monitor is None:
        raise HTTPException(status_code=404, detail="Monitor not found")
    return monitor


@router.post("", response_model=MonitorRead, status_code=status.HTTP_201_CREATED)
def create_monitor(payload: MonitorCreate, session: SessionDependency) -> Monitor:
    monitor = Monitor(name=payload.name, url=str(payload.url))
    session.add(monitor)
    session.commit()
    session.refresh(monitor)
    return monitor


@router.get("", response_model=list[MonitorRead])
def list_monitors(session: SessionDependency) -> list[Monitor]:
    statement = select(Monitor).order_by(Monitor.created_at, Monitor.id)
    return list(session.scalars(statement))


@router.get("/{monitor_id}", response_model=MonitorRead)
def get_monitor(monitor_id: int, session: SessionDependency) -> Monitor:
    return _monitor_or_404(session, monitor_id)


@router.delete(
    "/{monitor_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_monitor(monitor_id: int, session: SessionDependency) -> Response:
    monitor = _monitor_or_404(session, monitor_id)
    session.delete(monitor)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{monitor_id}/checks",
    response_model=CheckResultRead,
    status_code=status.HTTP_201_CREATED,
)
def create_check(monitor_id: int, session: SessionDependency) -> CheckResult:
    monitor = _monitor_or_404(session, monitor_id)
    try:
        outcome = execute_check(monitor.url)
    except UnsafeDestinationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    result = CheckResult(
        monitor_id=monitor.id,
        status=outcome.status,
        status_code=outcome.status_code,
        latency_ms=outcome.latency_ms,
        error_type=outcome.error_type,
    )
    session.add(result)
    session.commit()
    session.refresh(result)
    return result


@router.get("/{monitor_id}/checks", response_model=list[CheckResultRead])
def list_checks(monitor_id: int, session: SessionDependency) -> list[CheckResult]:
    _monitor_or_404(session, monitor_id)
    statement = (
        select(CheckResult)
        .where(CheckResult.monitor_id == monitor_id)
        .order_by(CheckResult.checked_at.desc(), CheckResult.id.desc())
    )
    return list(session.scalars(statement))
