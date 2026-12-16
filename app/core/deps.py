import jwt
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database import get_db
from app.models import User
from app.models.enums import UserRole

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")

# Roles that may see and manage every branch
ALL_BRANCH_ROLES = {UserRole.admin, UserRole.bme_head}


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    error = HTTPException(
        status_code=401,
        detail="Invalid or expired token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise error

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise error
    return user


def require_roles(*roles: UserRole):
    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="You do not have permission for this action")
        return user

    return checker


def user_centre_scope(user: User) -> int | None:
    """None means all branches. Otherwise the one centre this user may access."""
    if user.role in ALL_BRANCH_ROLES:
        return None
    if user.centre_id is None:
        raise HTTPException(403, "Your account has no branch assigned. Ask the admin.")
    return user.centre_id
def staff_only(user: User = Depends(get_current_user)) -> User:
    """Blocks ward staff (department_user). BME staff, HOD and admin pass."""
    if user.role == UserRole.department_user:
        raise HTTPException(403, "This section is not available for your role")
    return user