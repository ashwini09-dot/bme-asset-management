from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import ComplaintStatus, PriorityLevel, UserRole
from app.schemas.equipment import NameOut


class EquipmentBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asset_tag: str
    centre: NameOut
    type: NameOut


class ComplaintCreate(BaseModel):
    equipment_id: int
    problem: str = Field(min_length=5, max_length=2000)
    priority: PriorityLevel = PriorityLevel.medium

    @field_validator("problem", mode="before")
    @classmethod
    def clean_problem(cls, v):
        return v.strip() if isinstance(v, str) else v


class ComplaintOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticket_no: str
    equipment: EquipmentBrief
    problem: str
    priority: PriorityLevel
    status: ComplaintStatus
    raised_by_name: str | None
    assigned_to: int | None
    root_cause: str | None
    action_taken: str | None
    repair_cost: Decimal
    opened_at: datetime
    closed_at: datetime | None


class ComplaintAssign(BaseModel):
    assigned_to: int


class ComplaintStatusUpdate(BaseModel):
    status: ComplaintStatus

    @field_validator("status")
    @classmethod
    def only_work_states(cls, v):
        if v not in (ComplaintStatus.in_progress, ComplaintStatus.waiting_parts):
            raise ValueError("status must be in_progress or waiting_parts. Use /close to close.")
        return v


class ComplaintClose(BaseModel):
    root_cause: str = Field(min_length=3, max_length=2000)
    action_taken: str = Field(min_length=3, max_length=2000)
    repair_cost: Decimal = Field(default=Decimal("0"), ge=0)


class AssigneeOut(BaseModel):
    id: int
    full_name: str
    role: UserRole
    on_duty: bool