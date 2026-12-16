from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.audit import jsonable, log_change
from app.core.deps import get_current_user, require_roles, staff_only, user_centre_scope
from app.database import get_db
from app.models import AuditLog, Centre, Department, Equipment, EquipmentType, User, Vendor
from app.models.enums import EquipmentStatus, UserRole
from app.schemas.equipment import (
    EquipmentCreate,
    EquipmentOut,
    EquipmentUpdate,
    HistoryOut,
)

router = APIRouter(prefix="/equipment", tags=["Equipment"])

CAN_ADD = require_roles(UserRole.admin, UserRole.bme_head, UserRole.bme_engineer)
NOT_EMPTY = ("department_id", "type_id", "maintenance_type", "status")


def with_links():
    """Load centre, department and type in the same query as the equipment."""
    return (
        joinedload(Equipment.centre),
        joinedload(Equipment.department),
        joinedload(Equipment.type),
    )


def find_in_scope(db: Session, equipment_id: int, user: User) -> Equipment | None:
    stmt = select(Equipment).where(Equipment.id == equipment_id, Equipment.is_active)
    scope = user_centre_scope(user)
    if scope is not None:
        stmt = stmt.where(Equipment.centre_id == scope)
    return db.scalars(stmt).first()


def reload(db: Session, equipment_id: int) -> Equipment:
    stmt = select(Equipment).options(*with_links()).where(Equipment.id == equipment_id)
    return db.scalars(stmt).one()


class DeviceChoice(BaseModel):
    id: int
    asset_tag: str
    type_name: str
    department_name: str


# ---- Fixed paths come FIRST. "/lookup" must be above "/{equipment_id}". ----

@router.get("", response_model=list[EquipmentOut], dependencies=[Depends(staff_only)])
def list_equipment(
    skip: int = 0,
    limit: int = Query(50, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Equipment).options(*with_links()).where(Equipment.is_active)

    scope = user_centre_scope(user)
    if scope is not None:
        stmt = stmt.where(Equipment.centre_id == scope)

    stmt = stmt.order_by(Equipment.asset_tag).offset(skip).limit(limit)
    return db.scalars(stmt).all()


@router.get("/lookup", response_model=list[DeviceChoice])
def device_choices(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """A short list of devices for the 'raise complaint' dropdown. No costs or suppliers."""
    stmt = (
        select(Equipment)
        .options(joinedload(Equipment.type), joinedload(Equipment.department))
        .where(Equipment.is_active, Equipment.status != EquipmentStatus.condemned)
    )
    scope = user_centre_scope(user)
    if scope is not None:
        stmt = stmt.where(Equipment.centre_id == scope)
    if user.role == UserRole.department_user and user.department_id is not None:
        stmt = stmt.where(Equipment.department_id == user.department_id)

    devices = db.scalars(stmt.order_by(Equipment.asset_tag).limit(500)).all()
    return [
        DeviceChoice(
            id=d.id,
            asset_tag=d.asset_tag,
            type_name=d.type.name,
            department_name=d.department.name,
        )
        for d in devices
    ]


# ---- Paths with a device number come AFTER the fixed ones ----

@router.get("/{equipment_id}", response_model=EquipmentOut, dependencies=[Depends(staff_only)])
def get_equipment(
    equipment_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Equipment).options(*with_links()).where(Equipment.id == equipment_id)

    scope = user_centre_scope(user)
    if scope is not None:
        stmt = stmt.where(Equipment.centre_id == scope)

    item = db.scalars(stmt).first()
    if item is None:
        raise HTTPException(status_code=404, detail="Equipment not found")
    return item


@router.post("", response_model=EquipmentOut, status_code=201)
def create_equipment(
    data: EquipmentCreate,
    user: User = Depends(CAN_ADD),
    db: Session = Depends(get_db),
):
    # 0. Branch staff may only add to their own branch
    scope = user_centre_scope(user)
    if scope is not None and data.centre_id != scope:
        raise HTTPException(403, "You can only add equipment to your own branch")

    # 1. The asset tag must be new
    if db.scalar(select(Equipment.id).where(Equipment.asset_tag == data.asset_tag)):
        raise HTTPException(409, f"Asset tag {data.asset_tag} already exists")

    # 2. The linked rows must exist
    checks = [
        (Centre, data.centre_id, "centre_id"),
        (Department, data.department_id, "department_id"),
        (EquipmentType, data.type_id, "type_id"),
    ]
    if data.supplier_id is not None:
        checks.append((Vendor, data.supplier_id, "supplier_id"))

    for table, row_id, field in checks:
        if db.get(table, row_id) is None:
            raise HTTPException(422, f"{field} {row_id} does not exist")

    # 3. Frequencies come from the equipment type, not from the user
    etype = db.get(EquipmentType, data.type_id)
    values = data.model_dump()
    values["pm_per_year"] = etype.default_pm_per_year
    values["cal_per_year"] = etype.default_cal_per_year
    if values["life_years"] is None:
        values["life_years"] = etype.default_life_years

    # 4. Save
    item = Equipment(**values)
    db.add(item)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Could not save: the data conflicts with an existing record")

    return reload(db, item.id)


@router.patch("/{equipment_id}", response_model=EquipmentOut)
def update_equipment(
    equipment_id: int,
    data: EquipmentUpdate,
    user: User = Depends(CAN_ADD),
    db: Session = Depends(get_db),
):
    item = find_in_scope(db, equipment_id, user)
    if item is None:
        raise HTTPException(404, "Equipment not found")
    if item.status == EquipmentStatus.condemned:
        raise HTTPException(409, "This equipment is condemned and cannot be edited")

    changes = data.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(422, "Nothing to change")

    for field in NOT_EMPTY:
        if field in changes and changes[field] is None:
            raise HTTPException(422, f"{field} cannot be empty")

    # Status is managed by complaints while a device is under repair
    if (
        "status" in changes
        and changes["status"] != item.status
        and item.status == EquipmentStatus.under_repair
    ):
        raise HTTPException(409, "Status is managed by complaints while under repair")

    # The linked rows must exist
    checks = []
    if changes.get("department_id") is not None:
        checks.append((Department, changes["department_id"], "department_id"))
    if changes.get("type_id") is not None:
        checks.append((EquipmentType, changes["type_id"], "type_id"))
    if changes.get("supplier_id") is not None:
        checks.append((Vendor, changes["supplier_id"], "supplier_id"))
    for table, row_id, field in checks:
        if db.get(table, row_id) is None:
            raise HTTPException(422, f"{field} {row_id} does not exist")

    # The warranty cannot end before installation (compare with the stored value too)
    installed = changes.get("installation_date", item.installation_date)
    warranty = changes.get("warranty_expiry", item.warranty_expiry)
    if installed and warranty and warranty < installed:
        raise HTTPException(422, "warranty_expiry cannot be before installation_date")

    # Apply only what really changed, and remember old and new for the audit trail
    diff = {}
    for field, new in changes.items():
        old = getattr(item, field)
        if old != new:
            diff[field] = {"from": jsonable(old), "to": jsonable(new)}
            setattr(item, field, new)

    # A new type means new PM and calibration frequencies
    if "type_id" in diff:
        etype = db.get(EquipmentType, item.type_id)
        for field, new in (
            ("pm_per_year", etype.default_pm_per_year),
            ("cal_per_year", etype.default_cal_per_year),
        ):
            old = getattr(item, field)
            if old != new:
                diff[field] = {"from": jsonable(old), "to": jsonable(new)}
                setattr(item, field, new)

    if diff:
        log_change(db, user, "UPDATE", "equipment", item.id, diff)
        db.commit()

    return reload(db, item.id)


@router.get(
    "/{equipment_id}/history",
    response_model=list[HistoryOut],
    dependencies=[Depends(staff_only)],
)
def equipment_history(
    equipment_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if find_in_scope(db, equipment_id, user) is None:
        raise HTTPException(404, "Equipment not found")

    stmt = (
        select(AuditLog, User.full_name)
        .outerjoin(User, User.id == AuditLog.user_id)
        .where(AuditLog.table_name == "equipment", AuditLog.record_id == equipment_id)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    )
    return [
        HistoryOut(
            id=log.id,
            action=log.action,
            user_name=name,
            details=log.details,
            created_at=log.created_at,
        )
        for log, name in db.execute(stmt).all()
    ]