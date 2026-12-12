from datetime import datetime, timedelta, timezone

from app.core.config import settings


def duty_cutoff() -> datetime:
    """A duty start earlier than this has expired (the person forgot to switch off)."""
    return datetime.now(timezone.utc) - timedelta(hours=settings.duty_max_hours)


def is_on_duty(user) -> bool:
    return user.duty_since is not None and user.duty_since > duty_cutoff()