from datetime import date
from decimal import Decimal

from pydantic import BaseModel


class OverviewOut(BaseModel):
    id: int
    asset_tag: str
    centre_location: str
    region: str | None
    centre_age_years: Decimal | None
    department: str
    equipment: str
    make: str | None
    model: str | None
    serial_no: str | None
    supplier_name: str | None
    equipment_cost: Decimal | None
    installation_date: date | None
    equipment_age_years: Decimal | None
    equipment_life: Decimal | None
    pct_used_life: Decimal | None
    replacement_due_on: date | None
    warranty_balance_months: Decimal | None
    warranty_balance_months: Decimal | None
    maintenance_type: str
    maintenance_coverage: str
    amc_end_date: date | None
    amc_renewal_alert: str
    pm_per_year: Decimal | None
    pm_last_done: date | None
    pm_next_due: date | None
    cal_per_year: Decimal | None
    cal_last_done: date | None
    cal_next_due: date | None
    status: str
    remarks: str | None