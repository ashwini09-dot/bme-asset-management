from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.overview import OverviewOut

router = APIRouter(prefix="/overview", tags=["Overview"])


@router.get("", response_model=list[OverviewOut])
def list_overview(
    centre: str | None = None,
    department: str | None = None,
    status: str | None = None,
    coverage: str | None = None,
    skip: int = 0,
    limit: int = Query(50, le=200),
    db: Session = Depends(get_db),
):
    sql = """
        SELECT o.*, c.maintenance_coverage
        FROM equipment_overview o
        JOIN equipment_coverage c ON c.equipment_id = o.id
        WHERE 1=1
    """
    params: dict = {"skip": skip, "limit": limit}

    if centre:
        sql += " AND o.centre_location ILIKE '%' || :centre || '%'"
        params["centre"] = centre.strip()
    if department:
        sql += " AND o.department ILIKE '%' || :department || '%'"
        params["department"] = department.strip()
    if status:
        sql += " AND LOWER(o.status::text) = LOWER(:status)"
        params["status"] = status.strip()
    if coverage:
        sql += " AND LOWER(c.maintenance_coverage) = LOWER(:coverage)"
        params["coverage"] = coverage.strip()

    sql += " ORDER BY o.asset_tag OFFSET :skip LIMIT :limit"

    rows = db.execute(text(sql), params).mappings().all()
    return [dict(row) for row in rows]