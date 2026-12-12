import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session, joinedload

from app.core.deps import ALL_BRANCH_ROLES, get_current_user, require_roles, user_centre_scope
from app.core.duty import duty_cutoff, is_on_duty
from app.database import get_db
from app.models import Complaint, Equipment, User
from app.models.enums import ComplaintStatus, EquipmentStatus, PriorityLevel, UserRole
from app.schemas.complaint import (
    AssigneeOut,
    ComplaintAssign,
    ComplaintClose,
    ComplaintCreate,
    ComplaintOut,
    ComplaintStatusUpdate,
)
from app.core.notify import add_notifications, new_complaint_recipients, notify_raiser

router = APIRouter(prefix="/complaints", tags=["Complaints"])

# Who may manage complaints (assign, reassign)
MANAGERS = (UserRole.admin, UserRole.bme_head, UserRole.bme_engineer)
# Who may do the repair work (take, work on, close)
WORKERS = {UserRole.admin, UserRole.bme_head, UserRole.bme_engineer, UserRole.technician}

# The only legal status moves once work has started
ALLOWED_NEXT = {
    ComplaintStatus.assigned: {ComplaintStatus.in_progress},
    ComplaintStatus.in_progress: {ComplaintStatus.waiting_parts},
    ComplaintStatus.waiting_parts: {ComplaintStatus.in_progress},
}


# ---------------------------------------------------------------- helpers
def with_equipment():
    """Load the device, its centre and its type together with the complaint."""
    return joinedload(Complaint.equipment).options(
        joinedload(Equipment.centre),
        joinedload(Equipment.type),
    )


def load_for_update(db: Session, complaint_id: int, user: User) -> Complaint:
    """Find a complaint inside the user's branch. Closed complaints are locked."""
    stmt = (
        select(Complaint)
        .join(Equipment, Equipment.id == Complaint.equipment_id)
        .where(Complaint.id == complaint_id)
    )
    scope = user_centre_scope(user)
    if scope is not None:
        stmt = stmt.where(Equipment.centre_id == scope)

    complaint = db.scalars(stmt).first()
    if complaint is None:
        raise HTTPException(404, "Complaint not found")
    if complaint.status == ComplaintStatus.closed:
        raise HTTPException(409, "This complaint is already closed and cannot be changed")
    return complaint


def check_can_work(user: User, complaint: Complaint) -> None:
    """Managers can always act. A technician only on a complaint assigned to them."""
    if user.role in MANAGERS:
        return
    if user.role == UserRole.technician and complaint.assigned_to == user.id:
        return
    raise HTTPException(403, "Only the assigned technician or a BME manager can do this")


def reload(db: Session, complaint_id: int) -> Complaint:
    """Read the complaint again with its linked names, for the response."""
    stmt = select(Complaint).options(with_equipment()).where(Complaint.id == complaint_id)
    return db.scalars(stmt).one()


# ------------------------------------------------------- raise and view
@router.post("", response_model=ComplaintOut, status_code=201)
def raise_complaint(
    data: ComplaintCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # 1. The device must exist, be active, and be inside the user's branch
    stmt = (
        select(Equipment)
        .options(joinedload(Equipment.centre))
        .where(Equipment.id == data.equipment_id, Equipment.is_active)
    )
    scope = user_centre_scope(user)
    if scope is not None:
        stmt = stmt.where(Equipment.centre_id == scope)

    device = db.scalars(stmt).first()
    if device is None:
        raise HTTPException(404, "Equipment not found")
    if device.status == EquipmentStatus.condemned:
        raise HTTPException(409, "This equipment is condemned. No complaints can be raised.")

    # 2. Save with a temporary ticket number, because the real one needs the id
    complaint = Complaint(
        ticket_no=f"TMP-{uuid.uuid4().hex[:20]}",
        equipment_id=device.id,
        raised_by=user.id,
        raised_by_name=user.full_name,
        problem=data.problem,
        priority=data.priority,
    )
    db.add(complaint)
    db.flush()  # PostgreSQL gives the row its id now

    # 3. Build the real ticket number: centre code, year, id
    year = datetime.now(timezone.utc).year
    complaint.ticket_no = f"{device.centre.code}-{year}-{complaint.id:05d}"

    # 4. NOTIFY: HOD, admin and the on-duty team of this branch
    add_notifications(
        db,
        new_complaint_recipients(db, device.centre_id),
        complaint,
        "complaint_raised",
        f"New {data.priority.value} complaint {complaint.ticket_no} on "
        f"{device.asset_tag}: {data.problem[:80]}",
        skip_user_id=user.id,
    )
    db.commit()

    return reload(db, complaint.id)


@router.get("", response_model=list[ComplaintOut])
def list_complaints(
    status: ComplaintStatus | None = None,
    priority: PriorityLevel | None = None,
    equipment_id: int | None = None,
    unassigned: bool = False,
    mine: bool = False,
    skip: int = 0,
    limit: int = Query(50, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Complaint)
        .join(Equipment, Equipment.id == Complaint.equipment_id)
        .options(with_equipment())
    )

    scope = user_centre_scope(user)
    if scope is not None:
        stmt = stmt.where(Equipment.centre_id == scope)

    if status:
        stmt = stmt.where(Complaint.status == status)
    if priority:
        stmt = stmt.where(Complaint.priority == priority)
    if equipment_id:
        stmt = stmt.where(Complaint.equipment_id == equipment_id)
    if unassigned:
        stmt = stmt.where(Complaint.status == ComplaintStatus.open)
    if mine:
        stmt = stmt.where(Complaint.assigned_to == user.id)

    stmt = stmt.order_by(Complaint.opened_at.desc()).offset(skip).limit(limit)
    return db.scalars(stmt).all()


@router.get("/{complaint_id}", response_model=ComplaintOut)
def get_complaint(
    complaint_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Complaint)
        .join(Equipment, Equipment.id == Complaint.equipment_id)
        .options(with_equipment())
        .where(Complaint.id == complaint_id)
    )
    scope = user_centre_scope(user)
    if scope is not None:
        stmt = stmt.where(Equipment.centre_id == scope)

    item = db.scalars(stmt).first()
    if item is None:
        raise HTTPException(404, "Complaint not found")
    return item


# ------------------------------------------------ take, assign, work, close
@router.post("/{complaint_id}/take", response_model=ComplaintOut)
def take_complaint(
    complaint_id: int,
    user: User = Depends(require_roles(*WORKERS)),
    db: Session = Depends(get_db),
):
    complaint = load_for_update(db, complaint_id, user)  # branch rule, not closed

    if complaint.status != ComplaintStatus.open:
        raise HTTPException(409, "This complaint is already assigned to someone")

    # Atomic claim: succeeds only if the complaint is STILL open at this instant
    result = db.execute(
        update(Complaint)
        .where(Complaint.id == complaint_id, Complaint.status == ComplaintStatus.open)
        .values(assigned_to=user.id, status=ComplaintStatus.assigned)
    )
    if result.rowcount == 0:
        db.rollback()
        raise HTTPException(409, "Someone else just took this complaint")

    # NOTIFY: the person who raised it
    notify_raiser(
        db, complaint, user, "taken",
        f"Your complaint {complaint.ticket_no} was taken by {user.full_name}",
    )
    db.commit()
    return reload(db, complaint_id)


@router.get("/{complaint_id}/assignees", response_model=list[AssigneeOut])
def list_assignees(
    complaint_id: int,
    include_off_duty: bool = False,
    user: User = Depends(require_roles(*MANAGERS)),
    db: Session = Depends(get_db),
):
    if include_off_duty and user.role not in ALL_BRANCH_ROLES:
        raise HTTPException(403, "Only the HOD or admin can assign someone who is off duty")

    complaint = load_for_update(db, complaint_id, user)  # branch rule, not closed
    centre_id = complaint.equipment.centre_id

    stmt = select(User).where(
        User.is_active,
        User.role.in_(WORKERS),
        or_(User.role.in_(ALL_BRANCH_ROLES), User.centre_id == centre_id),
    )
    if not include_off_duty:
        stmt = stmt.where(User.duty_since > duty_cutoff())

    people = db.scalars(stmt.order_by(User.full_name)).all()
    return [
        AssigneeOut(id=p.id, full_name=p.full_name, role=p.role, on_duty=is_on_duty(p))
        for p in people
    ]


@router.patch("/{complaint_id}/assign", response_model=ComplaintOut)
def assign_complaint(
    complaint_id: int,
    data: ComplaintAssign,
    user: User = Depends(require_roles(*MANAGERS)),
    db: Session = Depends(get_db),
):
    complaint = load_for_update(db, complaint_id, user)

    assignee = db.get(User, data.assigned_to)
    if assignee is None or not assignee.is_active or assignee.role not in WORKERS:
        raise HTTPException(422, "assigned_to must be an active BME user")
    if (
        assignee.role not in ALL_BRANCH_ROLES
        and assignee.centre_id != complaint.equipment.centre_id
    ):
        raise HTTPException(422, "That user belongs to a different branch")

    complaint.assigned_to = assignee.id
    if complaint.status == ComplaintStatus.open:
        complaint.status = ComplaintStatus.assigned

    # NOTIFY: the assignee, and the person who raised it
    tag = complaint.equipment.asset_tag
    add_notifications(
        db, [assignee.id], complaint, "assigned",
        f"{complaint.ticket_no} on {tag} was assigned to you",
        skip_user_id=user.id,
    )
    if complaint.raised_by != assignee.id:
        notify_raiser(
            db, complaint, user, "assigned_info",
            f"Your complaint {complaint.ticket_no} was assigned to {assignee.full_name}",
        )
    db.commit()
    return reload(db, complaint_id)

@router.patch("/{complaint_id}/status", response_model=ComplaintOut)
def update_status(
    complaint_id: int,
    data: ComplaintStatusUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    complaint = load_for_update(db, complaint_id, user)
    check_can_work(user, complaint)

    if complaint.status == ComplaintStatus.open:
        raise HTTPException(409, "Assign the complaint before starting work")
    if data.status not in ALLOWED_NEXT.get(complaint.status, set()):
        raise HTTPException(
            409, f"Cannot move from {complaint.status.value} to {data.status.value}"
        )

    complaint.status = data.status
    device = complaint.equipment
    if device.status == EquipmentStatus.working:
        device.status = EquipmentStatus.under_repair
    db.commit()
    return reload(db, complaint_id)


@router.post("/{complaint_id}/close", response_model=ComplaintOut)
def close_complaint(
    complaint_id: int,
    data: ComplaintClose,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    complaint = load_for_update(db, complaint_id, user)
    check_can_work(user, complaint)

    if complaint.status == ComplaintStatus.open:
        raise HTTPException(409, "Assign the complaint before closing it")

    complaint.status = ComplaintStatus.closed
    complaint.root_cause = data.root_cause.strip()
    complaint.action_taken = data.action_taken.strip()
    complaint.repair_cost = data.repair_cost
    complaint.closed_at = datetime.now(timezone.utc)

    # Put the device back to working only if nothing else is being repaired on it
    device = complaint.equipment
    if device.status == EquipmentStatus.under_repair:
        others = db.scalar(
            select(func.count())
            .select_from(Complaint)
            .where(
                Complaint.equipment_id == device.id,
                Complaint.id != complaint.id,
                Complaint.status.in_(
                    [ComplaintStatus.in_progress, ComplaintStatus.waiting_parts]
                ),
            )
        )
        if others == 0:
            device.status = EquipmentStatus.working

    # NOTIFY: the person who raised it
    notify_raiser(
        db, complaint, user, "closed",
        f"Your complaint {complaint.ticket_no} on {device.asset_tag} is closed: "
        f"{complaint.action_taken[:80]}",
    )
    db.commit()
    return reload(db, complaint_id)