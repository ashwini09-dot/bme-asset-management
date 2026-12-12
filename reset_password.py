from getpass import getpass

from sqlalchemy import select

from app.core.security import hash_password
from app.database import SessionLocal
from app.models import User


def main():
    email = input("Email of the user: ").strip().lower()
    password = getpass("New password (hidden): ")
    confirm = getpass("Repeat new password: ")

    if len(password) < 8:
        raise SystemExit("Password must be at least 8 characters.")
    if password != confirm:
        raise SystemExit("Passwords do not match.")

    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            raise SystemExit("No user with this email.")
        user.password_hash = hash_password(password)
        user.is_active = True
        db.commit()
        print(f"Password reset for {email}")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()