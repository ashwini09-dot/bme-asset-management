from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.core.deps import ALL_BRANCH_ROLES
from app.core.duty import duty_cutoff
from app.models import Complaint, Notification, User
from app.models.enums import UserRole

BRANCH_WORKER_ROLES = (UserRole.bme_engineer, UserRole.technician)


def add_notifications(
    db: Session,
    user_ids,
    complaint: Complaint,
    kind: str,
    message: str,
    skip_user_id: int | None = None,
) -> None:
    """Queue one notification per person. Saved by the caller's commit."""
    for uid in set(user_ids):
        if uid == skip_user_id:
            continue
        db.add(
            Notification(user_id=uid, complaint_id=complaint.id, kind=kind, message=message)
        )


def notify_raiser(db: Session, complaint: Complaint, actor: User, kind: str, message: str) -> None:
    """Tell the person who raised the complaint, unless they did the action themselves."""
    if complaint.raised_by:
        add_notifications(db, [complaint.raised_by], complaint, kind, message, skip_user_id=actor.id)


def new_complaint_recipients(db: Session, centre_id: int) -> list[int]:
    """HOD and admin, plus BME staff of this branch who are on duty right now."""
    stmt = select(User.id).where(
        User.is_active,
        or_(
            User.role.in_(ALL_BRANCH_ROLES),
            and_(
                User.role.in_(BRANCH_WORKER_ROLES),
                User.centre_id == centre_id,
                User.duty_since > duty_cutoff(),
            ),
        ),
    )
    return list(db.scalars(stmt))