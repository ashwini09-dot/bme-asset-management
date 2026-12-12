from sqlalchemy import Boolean, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import ENUM
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.enums import MaintKind


class ChecklistItem(Base):
    __tablename__ = "checklist_items"
    __table_args__ = (UniqueConstraint("type_id", "kind", "text", name="uq_checklist_item"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    type_id: Mapped[int] = mapped_column(ForeignKey("equipment_types.id"), index=True)
    kind: Mapped[MaintKind] = mapped_column(
        ENUM(
            MaintKind,
            name="maint_kind",
            create_type=False,  # this PostgreSQL type already exists
            values_callable=lambda e: [m.value for m in e],
        ),
        default=MaintKind.PM,
        server_default="PM",
    )
    section: Mapped[str | None] = mapped_column(String(60))
    position: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(String(300))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")


class MaintenanceResult(Base):
    """One pass/fail/na answer for one checklist item, inside one PM record."""

    __tablename__ = "maintenance_results"
    __table_args__ = (
        UniqueConstraint("maintenance_log_id", "item_id", name="uq_result_item"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    maintenance_log_id: Mapped[int] = mapped_column(
        ForeignKey("maintenance_logs.id"), index=True
    )
    item_id: Mapped[int] = mapped_column(ForeignKey("checklist_items.id"))
    section: Mapped[str | None] = mapped_column(String(60))   # copied on the day
    item_text: Mapped[str] = mapped_column(String(300))       # copied on the day
    result: Mapped[str] = mapped_column(String(10))           # pass / fail / na
    remark: Mapped[str | None] = mapped_column(Text)