import base64
import time

import jwt
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app

SECRET = "dev_secret_vestia_2026_pad_32byte"
SECRET_B64 = base64.b64encode(SECRET.encode()).decode()


def make_token(sub: str = "test@vestia.com", roles: list[str] | None = None, issuer: str = "vestia-auth") -> str:
    payload = {
        "sub": sub,
        "roles": roles or ["CUSTOMER"],
        "iss": issuer,
        "iat": int(time.time()),
        "exp": int(time.time()) + 900,
    }
    return jwt.encode(payload, SECRET.encode(), algorithm="HS256")


@pytest.fixture()
def auth_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token()}"}


@pytest.fixture()
def admin_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token(roles=['ADMIN'])}"}


@pytest.fixture()
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
