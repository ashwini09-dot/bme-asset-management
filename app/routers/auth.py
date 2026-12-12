from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password, verify_password
from app.database import get_db
from app.models import User

from app.core.deps import get_current_user
from app.schemas.auth import Token, UserOut

router = APIRouter(prefix="/auth", tags=["Auth"])

# Used when the email is unknown, so a wrong email takes as long to reject
# as a wrong password. This stops people from probing which emails exist.
DUMMY_HASH = hash_password("not-a-real-password")


@router.post("/login", response_model=Token)
def login(
    form: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    email = form.username.strip().lower()
    user = db.scalar(select(User).where(User.email == email))

    hashed = user.password_hash if user else DUMMY_HASH
    password_ok = verify_password(form.password, hashed)

    if user is None or not password_ok or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return Token(access_token=create_access_token(user.id))

@router.get("/me", response_model=UserOut)
def read_me(user: User = Depends(get_current_user)):
    return user