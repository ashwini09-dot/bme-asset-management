from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.deps import get_current_user, require_roles, user_centre_scope
from app.database import get_db
from app.models import ChecklistItem, Equipment, EquipmentType, User
from app.models.enums import MaintKind, UserRole
from app.schemas.checklist import (
    ChecklistItemCreate,
    ChecklistItemOut,
    ChecklistItemUpdate,
    DeviceChecklistOut,
)

router = APIRouter(prefix="/checklists", tags=["Checklists"])

# Templates decide what an audit sees, so only the HOD and admin may change them
EDITORS = require_roles(UserRole.admin, UserRole.bme_head)


def active_items(db: Session, type_id: int, kind: MaintKind) -> list[ChecklistItem]:
    """The checklist an engineer sees: active items only, in display order."""
    stmt = (
        select(ChecklistItem)
        .where(
            ChecklistItem.type_id == type_id,
            ChecklistItem.kind == kind,
            ChecklistItem.is_active,
        )
        .order_by(ChecklistItem.position, ChecklistItem.id)
    )
    return list(db.scalars(stmt))


@router.get("/types/{type_id}", response_model=list[ChecklistItemOut])
def checklist_for_type(
    type_id: int,
    kind: MaintKind = MaintKind.PM,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if db.get(EquipmentType, type_id) is None:
        raise HTTPException(404, "Equipment type not found")
    return active_items(db, type_id, kind)


@router.get("/equipment/{equipment_id}", response_model=DeviceChecklistOut)
def checklist_for_device(
    equipment_id: int,
    kind: MaintKind = MaintKind.PM,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Equipment)
        .options(joinedload(Equipment.type))
        .where(Equipment.id == equipment_id, Equipment.is_active)
    )
    scope = user_centre_scope(user)
    if scope is not None:
        stmt = stmt.where(Equipment.centre_id == scope)

    device = db.scalars(stmt).first()
    if device is None:
        raise HTTPException(404, "Equipment not found")

    return DeviceChecklistOut(
        equipment_id=device.id,
        asset_tag=device.asset_tag,
        type=device.type,
        kind=kind,
        items=active_items(db, device.type_id, kind),
    )


@router.post("/types/{type_id}/items", response_model=ChecklistItemOut, status_code=201)
def add_item(
    type_id: int,
    data: ChecklistItemCreate,
    user: User = Depends(EDITORS),
    db: Session = Depends(get_db),
):
    if db.get(EquipmentType, type_id) is None:
        raise HTTPException(404, "Equipment type not found")

    position = data.position
    if position is None:  # add at the end of the list
        position = (
            db.scalar(
                select(func.coalesce(func.max(ChecklistItem.position), 0)).where(
                    ChecklistItem.type_id == type_id, ChecklistItem.kind == data.kind
                )
            )
            + 1
        )

    item = ChecklistItem(
        type_id=type_id,
        kind=data.kind,
        position=position,
        text=data.text,
        section=data.section,
    )
    db.add(item)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This item already exists in the checklist")
    return item


@router.patch("/items/{item_id}", response_model=ChecklistItemOut)
def update_item(
    item_id: int,
    data: ChecklistItemUpdate,
    user: User = Depends(EDITORS),
    db: Session = Depends(get_db),
):
    item = db.get(ChecklistItem, item_id)
    if item is None:
        raise HTTPException(404, "Checklist item not found")

    for field, value in data.model_dump(exclude_unset=True).items():
        if value is None:
            raise HTTPException(422, f"{field} cannot be empty")
        setattr(item, field, value)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Another item with this text already exists in the checklist")
    return item