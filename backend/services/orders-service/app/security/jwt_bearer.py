import base64
from functools import wraps
from typing import Any

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.models.customer import Customer

bearer_scheme = HTTPBearer(auto_error=False)


def _get_signing_key() -> bytes:
    try:
        return base64.b64decode(settings.JWT_SECRET)
    except Exception:
        return settings.JWT_SECRET.encode()


def decode_token(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(
            token,
            _get_signing_key(),
            algorithms=[settings.JWT_ALGORITHM],
            issuer=settings.JWT_ISSUER,
            options={"require": ["sub", "exp"]},
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token expired")
    except jwt.InvalidIssuerError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token issuer")
    except jwt.InvalidTokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token")


async def _resolve_customer(db: AsyncSession, email: str) -> Customer:
    result = await db.execute(
        select(Customer).where(Customer.email == email)
    )
    customer = result.scalar_one_or_none()
    if customer is None:
        try:
            customer = Customer(name=email.split("@")[0], email=email)
            db.add(customer)
            await db.flush()
            await db.refresh(customer)
        except Exception:
            await db.rollback()
            result = await db.execute(
                select(Customer).where(Customer.email == email)
            )
            customer = result.scalar_one_or_none()
            if customer is None:
                raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Could not resolve customer")
    return customer


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing token")
    payload = decode_token(credentials.credentials)
    customer = await _resolve_customer(db, payload["sub"])
    payload["customer_id"] = customer.id
    # Conservé pour le transmettre au stock-service (reserve/release)
    payload["access_token"] = credentials.credentials
    return payload


def require_role(*allowed_roles: str):
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, user: dict[str, Any] = Depends(get_current_user), **kwargs):
            user_roles = user.get("roles", [])
            if not any(r in allowed_roles for r in user_roles):
                raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions")
            return await func(*args, user=user, **kwargs)
        return wrapper
    return decorator
