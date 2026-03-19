"""Authentication routes: register, login, API key management."""
from __future__ import annotations

import hashlib
import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth.deps import get_current_user
from auth.jwt import create_access_token
from auth.passwords import hash_password, verify_password
from db.engine import get_db
from db.models import ApiKey, Organization, User
from utils.logging import get_logger

router = APIRouter(prefix="/api/auth", tags=["auth"])
logger = get_logger(__name__)


# --- Request/Response schemas ---

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=255)
    org_name: str = Field(min_length=1, max_length=255)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    org_id: str


class UserResponse(BaseModel):
    id: str
    email: str
    full_name: str
    role: str
    org_id: str
    org_name: str


class CreateApiKeyRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255, default="Default")


class ApiKeyResponse(BaseModel):
    id: str
    key: str  # Only returned on creation; never stored in plaintext
    key_prefix: str
    name: str


class ApiKeyListItem(BaseModel):
    id: str
    key_prefix: str
    name: str
    is_active: bool
    created_at: str
    last_used_at: str | None


# --- Routes ---

@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(body: RegisterRequest, db: AsyncSession = Depends(get_db)):
    """Register a new user and organization."""
    # Check if email already exists
    existing = await db.execute(select(User).where(User.email == body.email))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Email already registered")

    # Create org
    slug = body.org_name.lower().replace(" ", "-")[:100]
    # Ensure unique slug
    existing_org = await db.execute(select(Organization).where(Organization.slug == slug))
    if existing_org.scalar_one_or_none():
        slug = f"{slug}-{secrets.token_hex(4)}"

    org = Organization(name=body.org_name, slug=slug)
    db.add(org)
    await db.flush()

    # Create user
    user = User(
        email=body.email,
        hashed_password=hash_password(body.password),
        full_name=body.full_name,
        role="admin",
        org_id=org.id,
    )
    db.add(user)
    await db.flush()

    logger.info("user_registered", user_id=str(user.id), org_id=str(org.id))

    token = create_access_token({"sub": str(user.id), "org_id": str(org.id)})
    return TokenResponse(access_token=token, user_id=str(user.id), org_id=str(org.id))


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)):
    """Login with email and password."""
    result = await db.execute(select(User).where(User.email == body.email, User.is_active.is_(True)))
    user = result.scalar_one_or_none()
    if user is None or not verify_password(body.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    logger.info("user_login", user_id=str(user.id))
    token = create_access_token({"sub": str(user.id), "org_id": str(user.org_id)})
    return TokenResponse(access_token=token, user_id=str(user.id), org_id=str(user.org_id))


@router.get("/me", response_model=UserResponse)
async def get_me(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get current user profile."""
    result = await db.execute(select(Organization).where(Organization.id == user.org_id))
    org = result.scalar_one_or_none()
    return UserResponse(
        id=str(user.id),
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        org_id=str(user.org_id),
        org_name=org.name if org else "",
    )


@router.post("/api-keys", response_model=ApiKeyResponse, status_code=status.HTTP_201_CREATED)
async def create_api_key(
    body: CreateApiKeyRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new API key for programmatic access."""
    # Generate key: dic_<random 48 hex chars>
    raw_key = f"dic_{secrets.token_hex(24)}"
    key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
    key_prefix = raw_key[:12]

    api_key = ApiKey(
        key_hash=key_hash,
        key_prefix=key_prefix,
        name=body.name,
        org_id=user.org_id,
        created_by=user.id,
    )
    db.add(api_key)
    await db.flush()

    logger.info("api_key_created", key_id=str(api_key.id), user_id=str(user.id))
    return ApiKeyResponse(id=str(api_key.id), key=raw_key, key_prefix=key_prefix, name=body.name)


@router.get("/api-keys", response_model=list[ApiKeyListItem])
async def list_api_keys(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List API keys for the user's organization."""
    result = await db.execute(
        select(ApiKey).where(ApiKey.org_id == user.org_id).order_by(ApiKey.created_at.desc())
    )
    keys = result.scalars().all()
    return [
        ApiKeyListItem(
            id=str(k.id),
            key_prefix=k.key_prefix,
            name=k.name,
            is_active=k.is_active,
            created_at=k.created_at.isoformat(),
            last_used_at=k.last_used_at.isoformat() if k.last_used_at else None,
        )
        for k in keys
    ]


@router.delete("/api-keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_api_key(
    key_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Revoke (deactivate) an API key."""
    try:
        key_uuid = uuid.UUID(key_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid key ID")

    result = await db.execute(select(ApiKey).where(ApiKey.id == key_uuid, ApiKey.org_id == user.org_id))
    api_key = result.scalar_one_or_none()
    if api_key is None:
        raise HTTPException(status_code=404, detail="API key not found")

    api_key.is_active = False
    logger.info("api_key_revoked", key_id=key_id, user_id=str(user.id))
