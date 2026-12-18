import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.conftest import make_token


@pytest.mark.asyncio
async def test_cart_requires_auth():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/api/v1/cart")
        assert r.status_code == 401


@pytest.mark.asyncio
async def test_cart_rejects_bad_issuer():
    import time, jwt
    from app.security.jwt_bearer import _get_signing_key

    # Jeton correctement signé mais émis par un autre émetteur que vestia-auth
    bad_token = jwt.encode(
        {"sub": "x@x.com", "roles": [], "iss": "wrong", "exp": int(time.time()) + 3600},
        _get_signing_key(),
        algorithm="HS256",
    )
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get(
            "/api/v1/cart", headers={"Authorization": f"Bearer {bad_token}"}
        )
        assert r.status_code == 401
        assert "issuer" in r.json()["detail"].lower()
