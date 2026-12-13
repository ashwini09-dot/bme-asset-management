from getpass import getpass
from datetime import datetime, timezone
from sqlalchemy import select

from app.core.security import hash_password
from app.database import SessionLocal
from app.models import Centre, User
from app.models.enums import UserRole

ROLES = {r.value: r for r in UserRole}
ALL_BRANCH = {UserRole.admin, UserRole.bme_head}


def main():
    full_name = input("Full name: ").strip()
    email = input("Email: ").strip().lower()
    role_text = input(f"Role {list(ROLES)}: ").strip()
    password = getpass("Password (hidden): ")
    confirm = getpass("Repeat password: ")

    if not full_name or "@" not in email:
        raise SystemExit("Enter a name and a valid email.")
    if role_text not in ROLES:
        raise SystemExit("Unknown role.")
    if len(password) < 8:
        raise SystemExit("Password must be at least 8 characters.")
    if password != confirm:
        raise SystemExit("Passwords do not match.")

    role = ROLES[role_text]
    centre_code = ""
    if role not in ALL_BRANCH:
        centre_code = input("Centre code (e.g. LBN): ").strip().upper()

    db = SessionLocal()
    try:
        if db.scalar(select(User.id).where(User.email == email)):
            raise SystemExit("A user with this email already exists.")

        centre_id = None
        if role not in ALL_BRANCH:
            centre = db.scalar(select(Centre).where(Centre.code == centre_code))
            if centre is None:
                raise SystemExit(f"No centre with code {centre_code}.")
            centre_id = centre.id

        db.add(User(
            full_name=full_name,
            email=email,
            password_hash=hash_password(password),
            role=role,
            centre_id=centre_id,
            approved_at=datetime.now(timezone.utc),
        ))
        db.commit()
        print(f"{role.value} created: {email}")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()