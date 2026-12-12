"""add equipment coverage view

Revision ID: f12f3953f8d3
Revises: 10a4f8838200
Create Date: 2026-11-30 16:19:21.379415

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f12f3953f8d3'
down_revision: Union[str, Sequence[str], None] = '10a4f8838200'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
    CREATE VIEW equipment_coverage AS
    SELECT
        e.id AS equipment_id,
        CASE
            WHEN e.warranty_expiry >= CURRENT_DATE THEN 'UNDER WARRANTY'
            WHEN ac.contract_type IS NOT NULL      THEN ac.contract_type::text
            ELSE 'IN HOUSE'
        END AS maintenance_coverage
    FROM equipment e
    LEFT JOIN LATERAL (
        SELECT a.contract_type
        FROM amc_contracts a
        WHERE a.equipment_id = e.id
          AND CURRENT_DATE BETWEEN a.start_date AND a.end_date
        ORDER BY a.end_date DESC
        LIMIT 1
    ) ac ON TRUE
    """)


def downgrade() -> None:
    op.execute("DROP VIEW equipment_coverage")