from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import log_change
from app.core.deps import require_roles
from app.database import get_db
from app.models import Centre, User
from app.models.enums import UserRole
from app.schemas.signup import ApproveIn, PendingOut

router = APIRouter(prefix="/users", tags=["Users"])

APPROVERS = require_roles(UserRole.admin, UserRole.bme_head)


def find_pending(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None or user.is_active or user.approved_at is not None:
        raise HTTPException(404, "Request not found")
    return user


@router.get("/pending", response_model=list[PendingOut])
def pending_requests(user: User = Depends(APPROVERS), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(User)
        .where(User.is_active.is_(False), User.approved_at.is_(None))
        .order_by(User.created_at)
    ).all()
    return [
        PendingOut(
            id=r.id, full_name=r.full_name, email=r.email, signup_note=r.signup_note,
            centre_id=r.centre_id, created_at=r.created_at.isoformat(),
        )
        for r in rows
    ]


@router.post("/{user_id}/approve")
def approve(
    user_id: int,
    data: ApproveIn,
    approver: User = Depends(APPROVERS),
    db: Session = Depends(get_db),
):
    user = find_pending(db, user_id)
    if db.get(Centre, data.centre_id) is None:
        raise HTTPException(422, "centre_id does not exist")

    user.role = UserRole(data.role)
    user.centre_id = data.centre_id
    user.is_active = True
    user.approved_at = datetime.now(timezone.utc)
    log_change(db, approver, "APPROVE", "users", user.id,
               {"email": user.email, "role": data.role, "centre_id": data.centre_id})
    db.commit()
    return {"message": f"{user.full_name} can now log in"}


@router.post("/{user_id}/reject")
def reject(
    user_id: int,
    approver: User = Depends(APPROVERS),
    db: Session = Depends(get_db),
):
    user = find_pending(db, user_id)
    log_change(db, approver, "REJECT", "users", user.id, {"email": user.email})
    db.delete(user)          # a request that was never approved has no history to keep
    db.commit()
    return {"message": "Request rejected"}