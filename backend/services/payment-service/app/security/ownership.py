from typing import Any

# Rôles autorisés à consulter les paiements de tous les clients
STAFF_ROLES = {"ADMIN"}


def is_staff(user: dict[str, Any]) -> bool:
    return bool(STAFF_ROLES.intersection(user.get("roles") or []))


def owns(user: dict[str, Any], customer_email: str | None) -> bool:
    """Le client connecté (claim sub = email) est-il propriétaire de la ressource ?"""
    return is_staff(user) or (customer_email is not None and customer_email == user.get("sub"))
