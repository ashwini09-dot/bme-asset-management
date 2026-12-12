from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import EquipmentStatus, MaintenanceType


class NameOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class EquipmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asset_tag: str
    centre: NameOut
    department: NameOut
    type: NameOut
    supplier_id: int | None
    make: str | None
    model: str | None
    serial_no: str | None
    po_number: str | None
    po_date: date | None
    cost: Decimal | None
    installation_date: date | None
    life_years: Decimal | None
    warranty_years: Decimal | None
    warranty_expiry: date | None
    maintenance_type: MaintenanceType
    status: EquipmentStatus
    remarks: str | None


class EquipmentCreate(BaseModel):
    asset_tag: str = Field(min_length=3, max_length=60)
    centre_id: int
    department_id: int
    type_id: int
    supplier_id: int | None = None

    make: str | None = Field(default=None, max_length=100)
    model: str | None = Field(default=None, max_length=100)
    serial_no: str | None = Field(default=None, max_length=100)
    po_number: str | None = Field(default=None, max_length=80)
    po_date: date | None = None
    cost: Decimal | None = Field(default=None, ge=0)
    installation_date: date | None = None
    life_years: Decimal | None = Field(default=None, gt=0)
    warranty_years: Decimal | None = Field(default=None, ge=0)
    warranty_expiry: date | None = None
    maintenance_type: MaintenanceType = MaintenanceType.IN_HOUSE
    remarks: str | None = None

    @field_validator(
        "asset_tag", "make", "model", "serial_no", "po_number", "remarks",
        mode="before",
    )
    @classmethod
    def clean_text(cls, v):
        if isinstance(v, str):
            return v.strip() or None
        return v

    @field_validator("asset_tag")
    @classmethod
    def tag_upper(cls, v):
        return v.upper()

    @model_validator(mode="after")
    def check_dates(self):
        if (
            self.installation_date
            and self.warranty_expiry
            and self.warranty_expiry < self.installation_date
        ):
            raise ValueError("warranty_expiry cannot be before installation_date")
        return self


class EquipmentUpdate(BaseModel):
    """Only the fields that are sent are changed. Asset tag and centre cannot be edited."""

    department_id: int | None = None
    type_id: int | None = None
    supplier_id: int | None = None
    make: str | None = Field(default=None, max_length=100)
    model: str | None = Field(default=None, max_length=100)
    serial_no: str | None = Field(default=None, max_length=100)
    po_number: str | None = Field(default=None, max_length=80)
    po_date: date | None = None
    cost: Decimal | None = Field(default=None, ge=0)
    installation_date: date | None = None
    life_years: Decimal | None = Field(default=None, gt=0)
    warranty_years: Decimal | None = Field(default=None, ge=0)
    warranty_expiry: date | None = None
    maintenance_type: MaintenanceType | None = None
    status: EquipmentStatus | None = None
    remarks: str | None = None

    @field_validator("make", "model", "serial_no", "po_number", "remarks", mode="before")
    @classmethod
    def clean_text(cls, v):
        if isinstance(v, str):
            return v.strip() or None
        return v

    @field_validator("status")
    @classmethod
    def manual_status_only(cls, v):
        if v is not None and v not in (
            EquipmentStatus.working,
            EquipmentStatus.standby,
            EquipmentStatus.out_of_service,
        ):
            raise ValueError(
                "status can only be set to working, standby or out_of_service here"
            )
        return v


class HistoryOut(BaseModel):
    id: int
    action: str
    user_name: str | None
    details: dict | None
    created_at: datetime