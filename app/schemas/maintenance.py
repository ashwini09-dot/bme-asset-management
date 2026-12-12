from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import MaintKind

Result = Literal["pass", "fail", "follow_up", "not_found"]
ItemResult = Literal["pass", "fail", "na"]


class ChecklistEntry(BaseModel):
    item_id: int
    result: ItemResult
    remark: str | None = Field(default=None, max_length=500)

    @field_validator("remark", mode="before")
    @classmethod
    def clean_remark(cls, v):
        if isinstance(v, str):
            return v.strip() or None
        return v

    @model_validator(mode="after")
    def remark_on_fail(self):
        if self.result == "fail" and not self.remark:
            raise ValueError("a remark is required when an item fails")
        return self


class MaintenanceCreate(BaseModel):
    equipment_id: int
    kind: MaintKind
    done_on: date
    result: Result | None = None          # only used when there is no checklist
    findings: str | None = Field(default=None, max_length=2000)
    cost: Decimal | None = Field(default=None, ge=0)
    checklist: list[ChecklistEntry] | None = None

    @field_validator("findings", mode="before")
    @classmethod
    def clean_findings(cls, v):
        if isinstance(v, str):
            return v.strip() or None
        return v

    @field_validator("done_on")
    @classmethod
    def not_in_future(cls, v):
        if v > date.today():
            raise ValueError("done_on cannot be in the future")
        return v

    @model_validator(mode="after")
    def need_findings_if_not_pass(self):
        if self.result not in (None, "pass") and not self.findings:
            raise ValueError("findings are required when the result is not 'pass'")
        return self


class ResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    item_id: int
    section: str | None
    item_text: str
    result: str
    remark: str | None


class MaintenanceOut(BaseModel):
    id: int
    equipment_id: int
    asset_tag: str
    kind: MaintKind
    done_on: date
    done_by_name: str | None
    result: str
    findings: str | None
    cost: Decimal | None


class MaintenanceDetailOut(MaintenanceOut):
    checklist: list[ResultOut]


class DueOut(BaseModel):
    equipment_id: int
    asset_tag: str
    centre_location: str
    department: str
    equipment: str
    kind: str
    last_done: date | None
    due_on: date
    days_left: int