from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean, CheckConstraint, Date, DateTime, ForeignKey, Numeric, String, Text, func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.enums import (
    ContractType, EquipmentStatus, MaintenanceType, MaintKind, pg_enum,
)


class Equipment(Base):
    __tablename__ = "equipment"

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_tag: Mapped[str] = mapped_column(String(60), unique=True)

    centre_id: Mapped[int] = mapped_column(ForeignKey("centres.id"), index=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"), index=True)
    type_id: Mapped[int] = mapped_column(ForeignKey("equipment_types.id"), index=True)
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("vendors.id"))

    make: Mapped[str | None] = mapped_column(String(100))
    model: Mapped[str | None] = mapped_column(String(100))
    serial_no: Mapped[str | None] = mapped_column(String(100))
    po_number: Mapped[str | None] = mapped_column(String(80))
    po_date: Mapped[date | None] = mapped_column(Date)
    cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    installation_date: Mapped[date | None] = mapped_column(Date)
    life_years: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    warranty_years: Mapped[Decimal | None] = mapped_column(Numeric(3, 1))
    warranty_expiry: Mapped[date | None] = mapped_column(Date)

    maintenance_type: Mapped[MaintenanceType] = mapped_column(
        pg_enum(MaintenanceType, "maintenance_type"),
        default=MaintenanceType.IN_HOUSE,
        server_default="IN_HOUSE",
    )
    pm_per_year: Mapped[Decimal | None] = mapped_column(Numeric(4, 2))
    cal_per_year: Mapped[Decimal | None] = mapped_column(Numeric(4, 2))

    status: Mapped[EquipmentStatus] = mapped_column(
        pg_enum(EquipmentStatus, "equipment_status"),
        default=EquipmentStatus.working,
        server_default="working",
        index=True,
    )
    remarks: Mapped[str | None] = mapped_column(Text)
    qr_code: Mapped[str | None] = mapped_column(String(80), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # Python-side shortcuts: equipment.centre.name instead of a manual join
    centre: Mapped["Centre"] = relationship()
    department: Mapped["Department"] = relationship()
    type: Mapped["EquipmentType"] = relationship()
    supplier: Mapped["Vendor | None"] = relationship()

    # One device -> many history rows
    amc_contracts: Mapped[list["AmcContract"]] = relationship(back_populates="equipment")
    maintenance_logs: Mapped[list["MaintenanceLog"]] = relationship(back_populates="equipment")
    relocations: Mapped[list["EquipmentRelocation"]] = relationship(back_populates="equipment")
    complaints: Mapped[list["Complaint"]] = relationship(back_populates="equipment")


class EquipmentRelocation(Base):
    __tablename__ = "equipment_relocations"

    id: Mapped[int] = mapped_column(primary_key=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id"), index=True)
    from_centre_id: Mapped[int] = mapped_column(ForeignKey("centres.id"))
    to_centre_id: Mapped[int] = mapped_column(ForeignKey("centres.id"))
    from_department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"))
    to_department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"))
    relocated_on: Mapped[date] = mapped_column(Date)
    reason: Mapped[str | None] = mapped_column(Text)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))

    equipment: Mapped["Equipment"] = relationship(back_populates="relocations")


class AmcContract(Base):
    __tablename__ = "amc_contracts"
    __table_args__ = (CheckConstraint("end_date >= start_date", name="ck_amc_dates"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id"), index=True)
    contract_type: Mapped[ContractType] = mapped_column(pg_enum(ContractType, "contract_type"))
    vendor_id: Mapped[int | None] = mapped_column(ForeignKey("vendors.id"))
    quote_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    po_status: Mapped[str | None] = mapped_column(String(40))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date, index=True)
    period_years: Mapped[Decimal | None] = mapped_column(Numeric(3, 1))
    cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    payment_due_date: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)

    equipment: Mapped["Equipment"] = relationship(back_populates="amc_contracts")


class MaintenanceLog(Base):
    __tablename__ = "maintenance_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id"), index=True)
    kind: Mapped[MaintKind] = mapped_column(pg_enum(MaintKind, "maint_kind"))
    done_on: Mapped[date] = mapped_column(Date)
    done_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    result: Mapped[str] = mapped_column(String(30), default="pass", server_default="pass")
    findings: Mapped[str | None] = mapped_column(Text)
    cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))

    equipment: Mapped["Equipment"] = relationship(back_populates="maintenance_logs")