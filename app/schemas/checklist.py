from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import MaintKind
from app.schemas.equipment import NameOut


class ChecklistItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: MaintKind
    section: str | None
    position: int
    text: str
    is_active: bool


class ChecklistItemCreate(BaseModel):
    text: str = Field(min_length=3, max_length=300)
    kind: MaintKind = MaintKind.PM
    section: str | None = Field(default=None, max_length=60)
    position: int | None = Field(default=None, ge=1)

    @field_validator("text", mode="before")
    @classmethod
    def clean_text(cls, v):
        return v.strip() if isinstance(v, str) else v


class ChecklistItemUpdate(BaseModel):
    text: str | None = Field(default=None, min_length=3, max_length=300)
    section: str | None = Field(default=None, max_length=60)
    position: int | None = Field(default=None, ge=1)
    is_active: bool | None = None

    @field_validator("text", mode="before")
    @classmethod
    def clean_text(cls, v):
        return v.strip() if isinstance(v, str) else v


class DeviceChecklistOut(BaseModel):
    equipment_id: int
    asset_tag: str
    type: NameOut
    kind: MaintKind
    items: list[ChecklistItemOut]