from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gateway_python.auth import UserContext, get_current_user
from gateway_python.config import Settings, get_settings
from gateway_python.db.models import PersonalAccessToken, ServicePrincipal, User
from gateway_python.db.session import get_db
from gateway_python.iam_security import (
    generate_pat,
    verify_password,
    verify_pat_secret,
)
from gateway_python.token_issuer import create_access_token
from gateway_python.db.models import Role
from gateway_python.policy import require_route_policy

router = APIRouter(prefix="/v1", tags=["IAM"])

# --- Schemas ---
class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class CreatePATRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    scopes: list[str] = Field(default_factory=lambda: ["chat:write"])
    expires_in_days: int | None = Field(default=90, ge=1, le=365)


class PATCreatedResponse(BaseModel):
    id: str
    name: str
    token: str  # Returned ONCE at creation
    scopes: list[str]
    expires_at: datetime | None

# --- 3. User Login -> Mints JWT ---
@router.post("/auth/login")
async def login(
    body: LoginRequest,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    res = await db.execute(select(User).where(User.email == body.email))
    user = res.scalar_one_or_none()

    if not user or not user.is_active or not user.hashed_password:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    if not verify_password(body.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    token = create_access_token(
        user_id=str(user.id),
        roles=user.effective_roles,
        tier=user.tier,
        settings=settings,
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "user_id": str(user.id),
        "roles": user.effective_roles,
    }

# --- 1. User Creates a PAT ---
@router.post("/iam/pats", response_model=PATCreatedResponse, status_code=status.HTTP_201_CREATED)
async def create_user_pat(
    body: CreatePATRequest,
    current_user: UserContext = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.auth_method != "jwt":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only interactive user sessions (JWT) can mint user PATs",
        )

    full_token, prefix, hashed = generate_pat("user")
    expires_at = (
        datetime.now(timezone.utc) + timedelta(days=body.expires_in_days)
        if body.expires_in_days
        else None
    )

    pat = PersonalAccessToken(
        name=body.name,
        key_prefix=prefix,
        hashed_secret=hashed,
        user_id=current_user.user_id,
        scopes=body.scopes,
        expires_at=expires_at,
    )
    db.add(pat)
    await db.commit()
    await db.refresh(pat)

    return PATCreatedResponse(
        id=str(pat.id),
        name=pat.name,
        token=full_token,
        scopes=pat.scopes,
        expires_at=pat.expires_at,
    )

# --- 2. Service Principal Creates a PAT ---
@router.post("/iam/sp/pats", response_model=PATCreatedResponse, status_code=status.HTTP_201_CREATED)
async def create_sp_pat(
    body: CreatePATRequest,
    x_client_id: str = Header(..., alias="X-Client-ID"),
    x_client_secret: str = Header(..., alias="X-Client-Secret"),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(ServicePrincipal).where(ServicePrincipal.client_id == x_client_id)
    )
    sp = res.scalar_one_or_none()

    if not sp or not sp.is_active or not verify_pat_secret(x_client_secret, sp.hashed_secret):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid service principal credentials",
        )

    full_token, prefix, hashed = generate_pat("sp")
    expires_at = (
        datetime.now(timezone.utc) + timedelta(days=body.expires_in_days)
        if body.expires_in_days
        else None
    )

    pat = PersonalAccessToken(
        name=body.name,
        key_prefix=prefix,
        hashed_secret=hashed,
        service_principal_id=sp.id,
        scopes=body.scopes,
        expires_at=expires_at,
    )
    db.add(pat)
    await db.commit()
    await db.refresh(pat)

    return PATCreatedResponse(
        id=str(pat.id),
        name=pat.name,
        token=full_token,
        scopes=pat.scopes,
        expires_at=pat.expires_at,
    )



class AssignRoleRequest(BaseModel):
    email: EmailStr
    role_name: str


@router.post("/iam/users/assign-role")
async def assign_role_to_user(
    body: AssignRoleRequest,
    _admin: UserContext = Depends(require_route_policy("admin_panel")),
    db: AsyncSession = Depends(get_db),
):
    user_res = await db.execute(select(User).where(User.email == body.email))
    user = user_res.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    role_res = await db.execute(select(Role).where(Role.name == body.role_name))
    role = role_res.scalar_one_or_none()
    if not role:
        role = Role(name=body.role_name, description="Created via IAM API")
        db.add(role)
        await db.flush()

    if role not in user.roles:
        user.roles.append(role)
        await db.commit()
        await db.refresh(user)

    return {
        "email": user.email,
        "effective_roles": user.effective_roles,
    }