from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_roles
from app.database import get_db
from app.models import User, Vendor
from app.models.enums import UserRole
from app.schemas.vendors import VendorCreate, VendorOut, VendorUpdate

router = APIRouter(prefix="/vendors", tags=["Vendors"])

CAN_ADD = require_roles(UserRole.admin, UserRole.bme_head, UserRole.bme_engineer)
CAN_EDIT = require_roles(UserRole.admin, UserRole.bme_head)


def name_taken(db: Session, name: str, exclude_id: int | None = None) -> bool:
    stmt = select(Vendor.id).where(func.lower(Vendor.name) == name.lower())
    if exclude_id is not None:
        stmt = stmt.where(Vendor.id != exclude_id)
    return db.scalar(stmt) is not None


@router.get("/{vendor_id}", response_model=VendorOut)
def get_vendor(
    vendor_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    vendor = db.get(Vendor, vendor_id)
    if vendor is None:
        raise HTTPException(404, "Supplier not found")
    return vendor


@router.post("", response_model=VendorOut, status_code=201)
def create_vendor(
    data: VendorCreate,
    user: User = Depends(CAN_ADD),
    db: Session = Depends(get_db),
):
    if name_taken(db, data.name):
        raise HTTPException(409, "A supplier with this name already exists")

    vendor = Vendor(**data.model_dump())
    db.add(vendor)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A supplier with this name already exists")
    return vendor


@router.patch("/{vendor_id}", response_model=VendorOut)
def update_vendor(
    vendor_id: int,
    data: VendorUpdate,
    user: User = Depends(CAN_EDIT),
    db: Session = Depends(get_db),
):
    vendor = db.get(Vendor, vendor_id)
    if vendor is None:
        raise HTTPException(404, "Supplier not found")

    changes = data.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(422, "Nothing to change")
    if "name" in changes:
        if changes["name"] is None:
            raise HTTPException(422, "name cannot be empty")
        if name_taken(db, changes["name"], exclude_id=vendor.id):
            raise HTTPException(409, "Another supplier already has this name")

    for field, value in changes.items():
        setattr(vendor, field, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Another supplier already has this name")
    return vendor