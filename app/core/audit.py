from enum import Enum

from sqlalchemy.orm import Session

from app.models import AuditLog, User


def jsonable(value):
    """Turn dates, decimals and enums into plain text so they fit in JSON."""
    if value is None:
        return None
    if isinstance(value, Enum):
        return value.value
    return str(value)


def log_change(db: Session, user: User, action: str, table: str, record_id: int, details: dict) -> None:
    """Queue an audit row. The caller's commit saves it with the change itself."""
    db.add(
        AuditLog(
            user_id=user.id,
            action=action,
            table_name=table,
            record_id=record_id,
            details=details,
        )
    )