import enum
from sqlalchemy import Enum


def pg_enum(enum_cls, name: str) -> Enum:
    """Make a PostgreSQL ENUM that stores the VALUES ('working'), not the Python names."""
    return Enum(enum_cls, name=name, values_callable=lambda e: [m.value for m in e])


class UserRole(str, enum.Enum):
    admin = "admin"
    bme_head = "bme_head"
    bme_engineer = "bme_engineer"
    technician = "technician"
    department_user = "department_user"


class EquipmentStatus(str, enum.Enum):
    working = "working"
    under_repair = "under_repair"
    standby = "standby"
    out_of_service = "out_of_service"
    condemned = "condemned"


class MaintenanceType(str, enum.Enum):
    IN_HOUSE = "IN_HOUSE"
    AMC = "AMC"
    CMC = "CMC"


class ContractType(str, enum.Enum):
    AMC = "AMC"
    CMC = "CMC"


class MaintKind(str, enum.Enum):
    PM = "PM"
    CALIBRATION = "CALIBRATION"


class ComplaintStatus(str, enum.Enum):
    open = "open"
    assigned = "assigned"
    in_progress = "in_progress"
    waiting_parts = "waiting_parts"
    closed = "closed"


class PriorityLevel(str, enum.Enum):
    low = "low"
    medium = "medium"
    high = "high"
    urgent = "urgent"


class RiskClass(str, enum.Enum):
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"