from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from datetime import timedelta
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import require_roles
from app.core.duty import is_on_duty
from app.database import get_db
from app.models import User
from app.models.enums import UserRole

router = APIRouter(prefix="/duty", tags=["Duty"])

BME_ROLES = (
    UserRole.admin,
    UserRole.bme_head,
    UserRole.bme_engineer,
    UserRole.technician,
)


class DutyOut(BaseModel):
    on_duty: bool
    duty_since: datetime | None
    auto_off_at: datetime | None


def duty_status(user: User) -> DutyOut:
    on = is_on_duty(user)
    return DutyOut(
        on_duty=on,
        duty_since=user.duty_since if on else None,
        auto_off_at=(
            user.duty_since + timedelta(hours=settings.duty_max_hours) if on else None
        ),
    )


@router.get("/me", response_model=DutyOut)
def my_duty(user: User = Depends(require_roles(*BME_ROLES))):
    return duty_status(user)


@router.post("/on", response_model=DutyOut)
def go_on_duty(
    user: User = Depends(require_roles(*BME_ROLES)),
    db: Session = Depends(get_db),
):
    user.duty_since = datetime.now(timezone.utc)
    db.commit()
    return duty_status(user)


@router.post("/off", response_model=DutyOut)
def go_off_duty(
    user: User = Depends(require_roles(*BME_ROLES)),
    db: Session = Depends(get_db),
):
    user.duty_since = None
    db.commit()
    return duty_status(user)