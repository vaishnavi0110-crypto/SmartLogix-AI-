
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models.user import UserAccount
from backend.app.models.order import ClientAccount
from backend.app.security import (
    hash_password,
    verify_password,
    create_access_token,
    decode_access_token,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
bearer_scheme = HTTPBearer(auto_error=False)


# Allowed staff login roles
VALID_ROLES = {
    "admin",
    "accounts",
    "crm",
    "operations",
}


class LoginRequest(BaseModel):
    username: str
    password: str


class CreateUserRequest(BaseModel):
    username: str = Field(min_length=3, max_length=100)
    password: str = Field(min_length=4, max_length=128)
    full_name: str = Field(min_length=2, max_length=150)
    email: Optional[str] = None
    role: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=4, max_length=128)


class ChangeUsernameRequest(BaseModel):
    current_password: str
    new_username: str = Field(min_length=3, max_length=100)


# Authentication dependency
def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(
        bearer_scheme
    ),
    db: Session = Depends(get_db),
):
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Login required"
        )

    try:
        payload = decode_access_token(credentials.credentials)
        username = payload.get("sub")

        if not username:
            raise HTTPException(
                status_code=401,
                detail="Invalid login token"
            )

    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired login token"
        )

    user = db.query(UserAccount).filter(
        UserAccount.username == username
    ).first()

    if not user or not user.is_active:
        raise HTTPException(
            status_code=401,
            detail="User account is inactive or unavailable"
        )

    if user.role not in VALID_ROLES:
        raise HTTPException(
            status_code=403,
            detail="This login type is not allowed"
        )
    return user


# Role permission dependencies
def require_roles(*allowed_roles):
    def role_checker(
        current_user: UserAccount = Depends(get_current_user),
    ):
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=403,
                detail="You do not have permission to access this resource"
            )

        return current_user

    return role_checker


require_admin = require_roles("admin")
require_management = require_roles("admin")
require_accounts = require_roles("admin", "accounts")
require_operations = require_roles("admin", "operations")


# Login
@router.post("/login")
def login(
    request: LoginRequest,
    db: Session = Depends(get_db),
):
    user = db.query(UserAccount).filter(
        UserAccount.username == request.username
    ).first()

    if (
        not user
        or not verify_password(request.password, user.hashed_password)
    ):
        raise HTTPException(
            status_code=401,
            detail="Incorrect username or password"
        )

    if not user.is_active:
        raise HTTPException(
            status_code=403,
            detail="This account is inactive"
        )

    if user.role not in VALID_ROLES:
        raise HTTPException(
            status_code=403,
            detail="This login type is not allowed"
        )

    access_token = create_access_token({
    "sub": user.username
})

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "role": user.role,
        "username": user.username,
        "full_name": user.full_name,
        "must_change_password": user.must_change_password,
    }


# Current staff profile
@router.get("/me")
def get_my_account(
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    company = None

    if current_user.client_id:
        company = db.query(ClientAccount).filter(
            ClientAccount.id == current_user.client_id
        ).first()

    return {
        "id": current_user.id,
        "username": current_user.username,
        "full_name": current_user.full_name,
        "email": current_user.email,
        "role": current_user.role,
        "client_id": current_user.client_id,
        "client_name": company.client_name if company else None,
        "client_code": company.client_code if company else None,
        "is_active": current_user.is_active,
        "must_change_password": current_user.must_change_password,
    }


# Change password
@router.post("/change-password")
def change_password(
    request: ChangePasswordRequest,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    if not verify_password(
        request.current_password,
        current_user.hashed_password
    ):
        raise HTTPException(
            status_code=400,
            detail="Current password is incorrect"
        )

    if verify_password(
        request.new_password,
        current_user.hashed_password
    ):
        raise HTTPException(
            status_code=400,
            detail="New password must be different"
        )

    try:
        current_user.hashed_password = hash_password(
            request.new_password
        )
        current_user.must_change_password = False
        db.commit()

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to change password"
        )

    return {
        "message": "Password changed successfully. Please login again."
    }


# Change username
@router.post("/change-username")
def change_username(
    request: ChangeUsernameRequest,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    if not verify_password(
        request.current_password,
        current_user.hashed_password
    ):
        raise HTTPException(
            status_code=400,
            detail="Current password is incorrect"
        )

    new_username = request.new_username.strip()

    existing_user = db.query(UserAccount).filter(
        UserAccount.username == new_username,
        UserAccount.id != current_user.id
    ).first()

    if existing_user:
        raise HTTPException(
            status_code=409,
            detail="Username already exists"
        )

    try:
        current_user.username = new_username
        db.commit()

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to change username"
        )

    return {
        "message": "Username changed successfully. Please login again.",
        "new_username": new_username
    }


# Admin creates staff accounts
@router.post("/users", status_code=201)
def create_user(
    request: CreateUserRequest,
    db: Session = Depends(get_db),
    admin: UserAccount = Depends(require_admin),
):
    role = request.role.strip().lower()
    username = request.username.strip()
    email = request.email.strip().lower() if request.email else None

    if role not in VALID_ROLES or role == "admin":
        raise HTTPException(
            status_code=400,
            detail="Invalid role. Admin accounts require separate setup."
        )

    if db.query(UserAccount).filter(
        UserAccount.username == username
    ).first():
        raise HTTPException(
            status_code=409,
            detail="Username already exists"
        )

    if email and db.query(UserAccount).filter(
        UserAccount.email == email
    ).first():
        raise HTTPException(
            status_code=409,
            detail="Email already exists"
        )

    new_user = UserAccount(
        username=username,
        email=email,
        full_name=request.full_name.strip(),
        hashed_password=hash_password(request.password),
        role=role,
        is_active=True,
        must_change_password=True,
    )

    try:
        db.add(new_user)
        db.commit()
        db.refresh(new_user)

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to create user account"
        )

    return {
        "message": "User account created successfully",
        "username": new_user.username,
        "full_name": new_user.full_name,
        "role": new_user.role,
    }
