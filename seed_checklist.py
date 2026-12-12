from sqlalchemy import select, update

from app.database import SessionLocal
from app.models import ChecklistItem, EquipmentType
from app.models.enums import MaintKind

SECTIONS = [
    ("Safety checks", [
        "Supply voltage / AC voltage",
        "Grounding",
        "Site condition",
        "Battery test / backup",
        "Power supply indicators",
        "Functional test",
        "Self test",
        "Alarms check",
        "Keyboard / touch panel",
        "Check-out procedure",
        "Settings test",
        "Accuracy of values",
        "Display condition",
        "Mechanical movements",
    ]),
    ("Maintenance checks", [
        "Leak test",
        "Cleaning external surfaces",
        "Cables and accessories condition",
        "Printer head / roller check",
        "Data storage check",
        "Physical damage",
        "Dust filters",
        "Other parameters",
        "Medical gas filters (O2 / Air)",
        "Flow / pressure sensors",
        "Gas hose leak test",
        "Other accessories",
    ]),
]

# The nine example items from the first version of this script. Retired, not deleted.
OLD_SAMPLES = [
    "Inspect casing, display, cables and connectors for damage",
    "Power-on self test completes without errors",
    "Display brightness and screen clarity are acceptable",
    "Battery operation and charging checked",
    "Audible and visual alarms tested",
    "ECG leads and electrodes cables checked",
    "SpO2 probe and readings checked",
    "NIBP cuff, hose and pressure reading checked",
    "Equipment cleaned and disinfected",
]


def main():
    db = SessionLocal()
    try:
        types = db.scalars(select(EquipmentType)).all()
        if not types:
            raise SystemExit("No equipment types found.")

        added = 0
        for etype in types:
            db.execute(
                update(ChecklistItem)
                .where(
                    ChecklistItem.type_id == etype.id,
                    ChecklistItem.kind == MaintKind.PM,
                    ChecklistItem.text.in_(OLD_SAMPLES),
                )
                .values(is_active=False)
            )

            position = 0
            for section, labels in SECTIONS:
                for label in labels:
                    position += 1
                    exists = db.scalar(
                        select(ChecklistItem.id).where(
                            ChecklistItem.type_id == etype.id,
                            ChecklistItem.kind == MaintKind.PM,
                            ChecklistItem.text == label,
                        )
                    )
                    if not exists:
                        db.add(ChecklistItem(
                            type_id=etype.id, kind=MaintKind.PM,
                            section=section, position=position, text=label,
                        ))
                        added += 1

        db.commit()
        print(f"{len(types)} equipment type(s) checked, {added} items added.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()