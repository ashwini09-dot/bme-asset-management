"""add equipment overview view

Revision ID: 10a4f8838200
Revises: 77aeb6786bc3
Create Date: 2026-11-30 15:04:23.070042

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '10a4f8838200'
down_revision: Union[str, Sequence[str], None] = '77aeb6786bc3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
    CREATE VIEW equipment_overview AS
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
        CASE
            WHEN e.maintenance_type = 'IN_HOUSE'  THEN 'N/A (in-house)'
            WHEN amc.end_date IS NULL             THEN 'NO CONTRACT'
            WHEN amc.end_date < CURRENT_DATE      THEN 'EXPIRED'
            WHEN amc.end_date < CURRENT_DATE + 60 THEN 'RENEW SOON'
            ELSE 'OK'
        END AS amc_renewal_alert,
        e.pm_per_year,
        pm.last_done AS pm_last_done,
        (pm.last_done + (365.0 / NULLIF(e.pm_per_year, 0)) * INTERVAL '1 day')::date
              AS pm_next_due,
        e.cal_per_year,
        cal.last_done AS cal_last_done,
        (cal.last_done + (365.0 / NULLIF(e.cal_per_year, 0)) * INTERVAL '1 day')::date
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
    """)


def downgrade() -> None:
    op.execute("DROP VIEW equipment_overview")