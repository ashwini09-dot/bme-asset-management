# Importing every model here makes sure SQLAlchemy and Alembic "see" all tables.
from app.models.masters import Centre, Department, EquipmentType, Vendor
from app.models.user import User
from app.models.equipment import AmcContract, Equipment, EquipmentRelocation, MaintenanceLog
from app.models.complaint import Complaint
from app.models.notifications import Notification
from app.models.checklist import ChecklistItem, MaintenanceResult
from app.models.audit import AuditLog

__all__ = [
    "Centre", "Department", "EquipmentType", "Vendor", "User",
    "Equipment", "EquipmentRelocation", "AmcContract", "MaintenanceLog", "Complaint",
    "Notification", "ChecklistItem", "MaintenanceResult", "AuditLog"
]