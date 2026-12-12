from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, user_centre_scope
from app.database import get_db
from app.models import Centre, Department, EquipmentType, User, Vendor
from app.schemas.lookups import LookupOut
from app.schemas.vendors import VendorOut

router = APIRouter(tags=["Lookups"])


@router.get("/centres", response_model=list[LookupOut])
def list_centres(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(Centre).where(Centre.is_active)

    # Branch staff see only their own centre in the dropdown
    scope = user_centre_scope(user)
    if scope is not None:
        stmt = stmt.where(Centre.id == scope)

    return db.scalars(stmt.order_by(Centre.name)).all()


@router.get("/departments", response_model=list[LookupOut])
def list_departments(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(select(Department).order_by(Department.name)).all()


@router.get("/equipment-types", response_model=list[LookupOut])
def list_equipment_types(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(select(EquipmentType).order_by(EquipmentType.name)).all()


@router.get("/vendors", response_model=list[VendorOut])
def list_vendors(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(select(Vendor).order_by(Vendor.name)).all()