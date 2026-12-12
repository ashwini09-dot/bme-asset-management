"""due dates from installation and amc alert from contracts

Revision ID: 461f6a8b8a49
Revises: f88ed807951f
Create Date: 2026-12-09 07:03:31.475399

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '461f6a8b8a49'
down_revision: Union[str, Sequence[str], None] = 'f88ed807951f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


OLD_PM = "pm.last_done"
OLD_CAL = "cal.last_done"
OLD_ALERT = """CASE
            WHEN e.maintenance_type = 'IN_HOUSE'  THEN 'N/A (in-house)'
            WHEN amc.end_date IS NULL             THEN 'NO CONTRACT'
            WHEN amc.end_date < CURRENT_DATE      THEN 'EXPIRED'
            WHEN amc.end_date < CURRENT_DATE + 60 THEN 'RENEW SOON'
            ELSE 'OK'
        END"""

NEW_PM = "COALESCE(pm.last_done, e.installation_date)"
NEW_CAL = "COALESCE(cal.last_done, e.installation_date)"
NEW_ALERT = """CASE
            WHEN amc.end_date < CURRENT_DATE              THEN 'EXPIRED'
            WHEN amc.end_date < CURRENT_DATE + 60         THEN 'RENEW SOON'
            WHEN amc.end_date IS NOT NULL                 THEN 'OK'
            WHEN e.warranty_expiry >= CURRENT_DATE        THEN 'UNDER WARRANTY'
            ELSE 'IN HOUSE'
        END"""


def view_sql(pm_base: str, cal_base: str, alert: str) -> str:
    return f"""
    CREATE OR REPLACE VIEW equipment_overview AS
    SELECT
        e.id,
        e.asset_tag,
        c.name  AS centre_location,
        c.region,
        ROUND(((CURRENT_DATE - c.start_date) / 365.25)::numeric, 2) AS centre_age_years,
        d.name  AS department,
        t.name  AS equipment,
        e.make,
        e.model,
        e.serial_no,
        v.name  AS supplier_name,
        e.cost  AS equipment_cost,
        e.installation_date,
        ROUND(((CURRENT_DATE - e.installation_date) / 365.25)::numeric, 2) AS equipment_age_years,
        e.life_years AS equipment_life,
        ROUND(((CURRENT_DATE - e.installation_date) / 365.25)::numeric * 100
              / NULLIF(e.life_years, 0)) AS pct_used_life,
        (e.installation_date + (e.life_years * 365.25)::float8 * INTERVAL '1 day')::date
              AS replacement_due_on,
        e.warranty_expiry,
        ROUND(((e.warranty_expiry - CURRENT_DATE) / 30.4375)::numeric, 2)
              AS warranty_balance_months,
        e.maintenance_type,
        amc.end_date AS amc_end_date,
        {alert} AS amc_renewal_alert,
        e.pm_per_year,
        pm.last_done AS pm_last_done,
        ({pm_base} + (365.0 / NULLIF(e.pm_per_year, 0)) * INTERVAL '1 day')::date
              AS pm_next_due,
        e.cal_per_year,
        cal.last_done AS cal_last_done,
        ({cal_base} + (365.0 / NULLIF(e.cal_per_year, 0)) * INTERVAL '1 day')::date
              AS cal_next_due,
        e.status,
        e.remarks
    FROM equipment e
    JOIN centres c         ON c.id = e.centre_id
    JOIN departments d     ON d.id = e.department_id
    JOIN equipment_types t ON t.id = e.type_id
    LEFT JOIN vendors v    ON v.id = e.supplier_id
    LEFT JOIN LATERAL (
        SELECT end_date FROM amc_contracts a
        WHERE a.equipment_id = e.id
        ORDER BY end_date DESC LIMIT 1
    ) amc ON TRUE
    LEFT JOIN LATERAL (
        SELECT MAX(done_on) AS last_done FROM maintenance_logs m
        WHERE m.equipment_id = e.id AND m.kind = 'PM'
    ) pm ON TRUE
    LEFT JOIN LATERAL (
        SELECT MAX(done_on) AS last_done FROM maintenance_logs m
        WHERE m.equipment_id = e.id AND m.kind = 'CALIBRATION'
    ) cal ON TRUE
    WHERE e.is_active
    """


def upgrade() -> None:
    op.execute(view_sql(NEW_PM, NEW_CAL, NEW_ALERT))


def downgrade() -> None:
    op.execute(view_sql(OLD_PM, OLD_CAL, OLD_ALERT))