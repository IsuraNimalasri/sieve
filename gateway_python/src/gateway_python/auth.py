import secrets
from fastapi import Depends, HTTPException, Security, status
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
import jwt
from jwt.exceptions import InvalidTokenError
from pydantic import BaseModel, Field
import structlog


from gateway_python.config import Settings, get_settings


logger = structlog.get_logger("gateway_python.auth")

bearer_scheme = HTTPBearer(auto_error=False)
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

class UserContext(BaseModel):
    """Verified identity passed down to Policy, Rate Limit, Safety, and Routing."""

    user_id: str
    roles: list[str] = Field(default_factory=lambda: ["basic"])
    tier: str = "free"  # e.g., "free", "pro", "admin"
    auth_method: str  # "jwt" or "api_key"

def _verify_jwt(token: str, settings: Settings) -> UserContext:
    """Decodes and validates a Bearer JWT with pinned algorithm and claims."""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],  # Pin allowed algorithm
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={"require": ["exp", "sub", "iss", "aud"]},
        )
    except InvalidTokenError as exc:
        logger.warning("auth_failed", method="jwt", reason=type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    return UserContext(
        user_id=str(payload["sub"]),
        roles=payload.get("roles", ["basic"]),
        tier=payload.get("tier", "free"),
        auth_method="jwt",
    )


def _verify_api_key(raw_key: str, settings: Settings) -> UserContext:
    """Validates an X-API-Key header using constant-time comparison."""
    for configured_key, identity_spec in settings.api_keys.items():
        if secrets.compare_digest(raw_key.encode("utf-8"), configured_key.encode("utf-8")):
            user_id, role, tier = identity_spec.split(":")
            return UserContext(
                user_id=user_id,
                roles=[role],
                tier=tier,
                auth_method="api_key",
            )

    logger.warning("auth_failed", method="api_key", reason="invalid_key")
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid API key",
    )


async def get_current_user(
    bearer: HTTPAuthorizationCredentials | None = Security(bearer_scheme),
    api_key: str | None = Security(api_key_header),
    settings: Settings = Depends(get_settings),
) -> UserContext:
    """
    FastAPI dependency for Stage 1 (Authentication).
    Accepts either `Authorization: Bearer <jwt>` or `X-API-Key: <key>`.
    """
    if bearer is not None and bearer.credentials:
        user = _verify_jwt(bearer.credentials, settings)
    elif api_key:
        user = _verify_api_key(api_key, settings)
    else:
        logger.warning("auth_failed", reason="missing_credentials")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    logger.info(
        "auth_succeeded",
        user_id=user.user_id,
        roles=user.roles,
        tier=user.tier,
        method=user.auth_method,
    )
    return user