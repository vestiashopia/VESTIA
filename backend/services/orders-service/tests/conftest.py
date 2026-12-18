import time

import jwt
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.security.jwt_bearer import _get_signing_key


def make_token(sub: str = "test@vestia.com", roles: list[str] | None = None) -> str:
    # Même clé que celle utilisée par le service pour vérifier les jetons
    return jwt.encode(
        {
            "sub": sub,
            "roles": roles or ["CUSTOMER"],
            "iss": "vestia-auth",
            "iat": int(time.time()),
            "exp": int(time.time()) + 3600,
        },
        _get_signing_key(),
        algorithm="HS256",
    )


@pytest.fixture
def auth_headers():
    return {"Authorization": f"Bearer {make_token()}"}


@pytest.fixture
def admin_headers():
    return {"Authorization": f"Bearer {make_token(roles=['ADMIN'])}"}


@pytest.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
