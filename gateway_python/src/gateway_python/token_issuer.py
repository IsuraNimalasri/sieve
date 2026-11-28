# src/gateway_python/token_issuer.py
from datetime import datetime, timedelta, timezone
import jwt
from gateway_python.config import Settings


def create_access_token(
    user_id: str,
    roles: list[str],
    tier: str,
    settings: Settings,
    expires_minutes: int = 60,
) -> str:
    """Mints a signed JWT containing user identity and authorization claims."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "roles": roles,
        "tier": tier,
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expires_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)