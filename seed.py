from datetime import date
from decimal import Decimal

from sqlalchemy import select

from app.database import SessionLocal
from app.models import Centre, Department, Equipment, EquipmentType, Vendor


def get_or_create(db, cls, lookup: dict, **extra):
    """Find a row matching `lookup`. If it doesn't exist, create it."""
    obj = db.scalar(select(cls).filter_by(**lookup))
    if obj is None:
        obj = cls(**lookup, **extra)
        db.add(obj)
        db.flush()
    return obj


def main():
    db = SessionLocal()
    try:
        centre = get_or_create(
            db, Centre, {"code": "LBN"},
            name="LB Nagar", region="Telangana", start_date=date(2021, 2, 15),
        )
        dept = get_or_create(db, Department, {"code": "AMB"}, name="Ambulance")
        etype = get_or_create(
            db, EquipmentType, {"name": "PATIENT MONITOR"},
            default_life_years=Decimal("10"),
            default_pm_per_year=Decimal("2"),
            default_cal_per_year=Decimal("1"),
        )
        vendor = get_or_create(
            db, Vendor, {"name": "SKANRAY TECHNOLOGIES PVT LTD(ADITI MEDICAL SYSTEMS)"}
        )

        get_or_create(
            db, Equipment, {"asset_tag": "ANK/LBN/BME/AMB/PM/001"},
            centre_id=centre.id,
            department_id=dept.id,
            type_id=etype.id,
            supplier_id=vendor.id,
            make="SKANRAY",
            model="S500",
            serial_no="SN-H20GE1932",
            po_number="AMRCPL/BR/DM/524/2020-21",
            po_date=date(2020, 7, 28),
            cost=Decimal("90000"),
            installation_date=date(2020, 7, 21),
            life_years=Decimal("10"),
            warranty_years=Decimal("3"),
            warranty_expiry=date(2023, 7, 21),
            pm_per_year=Decimal("2"),
            cal_per_year=Decimal("1"),
            remarks="AVAILABLE",
        )

        db.commit()
        print("Sample data saved.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()