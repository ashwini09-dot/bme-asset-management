from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_roles, user_centre_scope
from app.database import get_db
from app.models import Equipment, MaintenanceLog, MaintenanceResult, User
from app.models.enums import EquipmentStatus, MaintKind, UserRole
from app.routers.checklists import active_items
from app.schemas.maintenance import (
    DueOut,
    MaintenanceCreate,
    MaintenanceDetailOut,
    MaintenanceOut,
    ResultOut,
)

router = APIRouter(prefix="/maintenance", tags=["Maintenance"])

BME_ROLES = (
    UserRole.admin,
    UserRole.bme_head,
    UserRole.bme_engineer,
    UserRole.technician,
)
CAN_RECORD = require_roles(*BME_ROLES)


def history_query():
    """Maintenance logs with the device tag and the name of who did the work."""
    return (
        select(MaintenanceLog, Equipment.asset_tag, User.full_name)
        .join(Equipment, Equipment.id == MaintenanceLog.equipment_id)
        .outerjoin(User, User.id == MaintenanceLog.done_by)
    )


def to_out(row) -> MaintenanceOut:
    log, asset_tag, done_by_name = row
    return MaintenanceOut(
        id=log.id,
        equipment_id=log.equipment_id,
        asset_tag=asset_tag,
        kind=log.kind,
        done_on=log.done_on,
        done_by_name=done_by_name,
        result=log.result,
        findings=log.findings,
        cost=log.cost,
    )


def to_detail(db: Session, row) -> MaintenanceDetailOut:
    base = to_out(row)
    results = db.scalars(
        select(MaintenanceResult)
        .where(MaintenanceResult.maintenance_log_id == base.id)
        .order_by(MaintenanceResult.id)
    ).all()
    return MaintenanceDetailOut(
        **base.model_dump(),
        checklist=[ResultOut.model_validate(r) for r in results],
    )


@router.post("", response_model=MaintenanceDetailOut, status_code=201)
def record_maintenance(
    data: MaintenanceCreate,
    user: User = Depends(CAN_RECORD),
    db: Session = Depends(get_db),
):
    # 1. The device must exist, be active, and be inside the user's branch
    stmt = select(Equipment).where(Equipment.id == data.equipment_id, Equipment.is_active)
    scope = user_centre_scope(user)
    if scope is not None:
        stmt = stmt.where(Equipment.centre_id == scope)

    device = db.scalars(stmt).first()
    if device is None:
        raise HTTPException(404, "Equipment not found")
    if device.status == EquipmentStatus.condemned:
        raise HTTPException(409, "This equipment is condemned. No maintenance can be recorded.")

    # 2. Work cannot predate the device
    if device.installation_date and data.done_on < device.installation_date:
        raise HTTPException(422, "done_on is before the installation date of this equipment")

    # 3. The same job cannot be recorded twice on the same day
    duplicate = db.scalar(
        select(MaintenanceLog.id).where(
            MaintenanceLog.equipment_id == device.id,
            MaintenanceLog.kind == data.kind,
            MaintenanceLog.done_on == data.done_on,
        )
    )
    if duplicate:
        raise HTTPException(409, f"A {data.kind.value} record for this date already exists")

    # 4. Checklist rules
    items = active_items(db, device.type_id, data.kind)
    entries = data.checklist or []

    if items:
        if not entries:
            raise HTTPException(
                422, "This equipment type has a checklist. Send a result for every item."
            )
        if data.result is not None:
            raise HTTPException(
                422, "result is calculated from the checklist. Do not send it."
            )

        sent_ids = [e.item_id for e in entries]
        if len(set(sent_ids)) != len(sent_ids):
            raise HTTPException(422, "The same checklist item was sent more than once")

        valid_ids = {i.id for i in items}
        unknown = set(sent_ids) - valid_ids
        if unknown:
            raise HTTPException(422, f"Unknown checklist item ids: {sorted(unknown)}")

        missing = [i.text for i in items if i.id not in set(sent_ids)]
        if missing:
            raise HTTPException(
                422,
                f"Missing results for {len(missing)} item(s), for example: "
                + "; ".join(missing[:3]),
            )

        overall = "fail" if any(e.result == "fail" for e in entries) else "pass"
    else:
        if entries:
            raise HTTPException(422, "No checklist is defined for this equipment type")
        overall = data.result or "pass"

    # 5. Save the record and its checklist answers together
    log = MaintenanceLog(
        equipment_id=device.id,
        kind=data.kind,
        done_on=data.done_on,
        done_by=user.id,
        result=overall,
        findings=data.findings,
        cost=data.cost,
    )
    db.add(log)
    db.flush()  # PostgreSQL gives the record its id now

    entry_by_id = {e.item_id: e for e in entries}
    for item in items:  # in template order
        entry = entry_by_id[item.id]
        db.add(
            MaintenanceResult(
                maintenance_log_id=log.id,
                item_id=item.id,
                section=item.section,
                item_text=item.text,
                result=entry.result,
                remark=entry.remark,
            )
        )
    db.commit()

    row = db.execute(history_query().where(MaintenanceLog.id == log.id)).one()
    return to_detail(db, row)


@router.get("", response_model=list[MaintenanceOut])
def maintenance_history(
    equipment_id: int | None = None,
    kind: MaintKind | None = None,
    skip: int = 0,
    limit: int = Query(50, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = history_query()

    scope = user_centre_scope(user)
    if scope is not None:
        stmt = stmt.where(Equipment.centre_id == scope)
    if equipment_id:
        stmt = stmt.where(MaintenanceLog.equipment_id == equipment_id)
    if kind:
        stmt = stmt.where(MaintenanceLog.kind == kind)

    stmt = (
        stmt.order_by(MaintenanceLog.done_on.desc(), MaintenanceLog.id.desc())
        .offset(skip)
        .limit(limit)
    )
    return [to_out(row) for row in db.execute(stmt).all()]


@router.get("/due", response_model=list[DueOut])
def due_list(
    days: int = Query(30, ge=0, le=365),
    kind: MaintKind | None = None,
    skip: int = 0,
    limit: int = Query(100, le=500),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """PM and calibration due within `days` days, including everything overdue."""
    sql = """
        SELECT d.*, (d.due_on - CURRENT_DATE) AS days_left
        FROM (
            SELECT o.id AS equipment_id, o.asset_tag, o.centre_location, o.department,
                   o.equipment, 'PM' AS kind, o.pm_last_done AS last_done,
                   o.pm_next_due AS due_on, eq.centre_id
            FROM equipment_overview o
            JOIN equipment eq ON eq.id = o.id
            WHERE o.pm_next_due IS NOT NULL AND eq.status::text <> 'condemned'

            UNION ALL

            SELECT o.id, o.asset_tag, o.centre_location, o.department,
                   o.equipment, 'CALIBRATION', o.cal_last_done,
                   o.cal_next_due, eq.centre_id
            FROM equipment_overview o
            JOIN equipment eq ON eq.id = o.id
            WHERE o.cal_next_due IS NOT NULL AND eq.status::text <> 'condemned'
        ) d
        WHERE d.due_on <= CURRENT_DATE + :days
    """
    params: dict = {"days": days, "skip": skip, "limit": limit}

    scope = user_centre_scope(user)
    if scope is not None:
        sql += " AND d.centre_id = :scope"
        params["scope"] = scope
    if kind:
        sql += " AND d.kind = :kind"
        params["kind"] = kind.value

    sql += " ORDER BY d.due_on, d.asset_tag OFFSET :skip LIMIT :limit"

    rows = db.execute(text(sql), params).mappings().all()
    return [dict(row) for row in rows]


# This route must stay LAST: "/due" would otherwise be read as an id
@router.get("/{maintenance_id}", response_model=MaintenanceDetailOut)
def get_maintenance(
    maintenance_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = history_query().where(MaintenanceLog.id == maintenance_id)
    scope = user_centre_scope(user)
    if scope is not None:
        stmt = stmt.where(Equipment.centre_id == scope)

    row = db.execute(stmt).first()
    if row is None:
        raise HTTPException(404, "Maintenance record not found")
    return to_detail(db, row)