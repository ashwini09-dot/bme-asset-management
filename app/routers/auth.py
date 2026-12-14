from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.deps import ALL_BRANCH_ROLES, get_current_user
from app.core.security import create_access_token, hash_password, verify_password
from app.database import get_db
from app.models import Centre, Department, Notification, User
from app.models.enums import UserRole
from app.schemas.auth import Token, UserOut
from app.schemas.signup import SignupIn

router = APIRouter(prefix="/auth", tags=["Auth"])

# Used when the email is unknown, so a wrong email takes as long to reject
# as a wrong password. This stops people from probing which emails exist.
DUMMY_HASH = hash_password("not-a-real-password")

SIGNUP_REPLY = {"message": "Account created. A manager must approve it before you can log in."}
MAX_PENDING = 50


@router.post("/login", response_model=Token)
def login(
    form: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    email = form.username.strip().lower()
    user = db.scalar(select(User).where(User.email == email))

    hashed = user.password_hash if user else DUMMY_HASH
    password_ok = verify_password(form.password, hashed)

    # Right password, but the account is still waiting for approval: say so clearly
    if user and password_ok and not user.is_active and user.approved_at is None:
        raise HTTPException(403, "Your account is waiting for approval by a manager")

    if user is None or not password_ok or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return Token(access_token=create_access_token(user.id))


@router.get("/signup-options")
def signup_options(db: Session = Depends(get_db)):
    """The centre and department lists for the sign-up form. Public: it shows names only."""
    centres = db.scalars(select(Centre).where(Centre.is_active).order_by(Centre.name)).all()
    departments = db.scalars(select(Department).order_by(Department.name)).all()
    return {
        "centres": [{"id": c.id, "name": c.name} for c in centres],
        "departments": [{"id": d.id, "name": d.name} for d in departments],
    }


@router.post("/signup", status_code=202)
def signup(data: SignupIn, db: Session = Depends(get_db)):
    centre = db.get(Centre, data.centre_id)
    department = db.get(Department, data.department_id)
    if centre is None or department is None:
        raise HTTPException(422, "Choose a valid centre and department")

    password_hash = hash_password(data.password)   # always hash, so timing never reveals anything

    # An email that already exists gets the SAME reply, so nobody can use
    # this form to find out who has an account.
    if db.scalar(select(User.id).where(User.email == data.email)):
        return SIGNUP_REPLY

    waiting = db.scalar(
        select(func.count()).select_from(User).where(
            User.is_active.is_(False), User.approved_at.is_(None)
        )
    )
    if waiting >= MAX_PENDING:
        raise HTTPException(429, "Too many requests are waiting. Please try again later.")

    where = f"{centre.name} / {department.name}"
    user = User(
        full_name=data.full_name,
        email=data.email,
        password_hash=password_hash,
        role=UserRole.department_user,   # the lowest role, until a manager decides
        centre_id=centre.id,             # what the person asked for. The manager confirms it.
        department_id=department.id,
        is_active=False,                 # cannot log in yet
        signup_note=where,
    )
    db.add(user)
    db.flush()

    # Tell every HOD and admin
    managers = db.scalars(
        select(User.id).where(User.is_active, User.role.in_(ALL_BRANCH_ROLES))
    ).all()
    for manager_id in managers:
        db.add(Notification(
            user_id=manager_id,
            complaint_id=None,
            kind="signup_request",
            message=f"New account from {user.full_name} ({user.email}) for {where}. Approve or reject it.",
        ))

    try:
        db.commit()
    except IntegrityError:           # two identical requests at the same instant
        db.rollback()
    return SIGNUP_REPLY
@router.get("/me", response_model=UserOut)
def read_me(user: User = Depends(get_current_user)):
    return user