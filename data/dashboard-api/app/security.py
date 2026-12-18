"""Vérification du JWT émis par auth-service (même clé que les autres services)."""
import base64
from typing import Any

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import settings

bearer_scheme = HTTPBearer(auto_error=False)

# Chaque vue du dashboard est réservée aux rôles qui en ont besoin :
#   ADMIN            tout (dont chiffre d'affaires et paiements)
#   LOGISTICS        stock, alertes, volumes vendus et expédiés (sans montants)
#   CATALOG_MANAGER  produits consultés, conversion, ruptures
FINANCE_ROLES = {"ADMIN"}
LOGISTICS_ROLES = {"ADMIN", "LOGISTICS"}
CATALOG_ROLES = {"ADMIN", "CATALOG_MANAGER"}
DASHBOARD_ROLES = FINANCE_ROLES | LOGISTICS_ROLES | CATALOG_ROLES


def _signing_key() -> bytes:
    try:
        return base64.b64decode(settings.JWT_SECRET)
    except Exception:  # noqa: BLE001
        return settings.JWT_SECRET.encode()


def _decode(credentials: HTTPAuthorizationCredentials | None) -> dict[str, Any]:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing token")
    try:
        payload = jwt.decode(
            credentials.credentials,
            _signing_key(),
            algorithms=["HS256"],
            issuer=settings.JWT_ISSUER,
            options={"require": ["sub", "exp"]},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token")
    return payload


def require_roles(allowed: set[str]):
    """Dépendance FastAPI : 401 sans jeton valide, 403 si aucun des rôles autorisés."""
    def dependency(
        credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    ) -> dict[str, Any]:
        payload = _decode(credentials)
        if not allowed.intersection(payload.get("roles") or []):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN, f"Reserved to {', '.join(sorted(allowed))}"
            )
        return payload
    return dependency


require_dashboard_role = require_roles(DASHBOARD_ROLES)
require_finance_role = require_roles(FINANCE_ROLES)
require_logistics_role = require_roles(LOGISTICS_ROLES)
require_catalog_role = require_roles(CATALOG_ROLES)
