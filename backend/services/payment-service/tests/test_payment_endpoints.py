import pytest

from tests.conftest import make_token


@pytest.mark.anyio
async def test_list_payments_requires_auth(client):
    r = await client.get("/api/v1/payments")
    assert r.status_code == 401


@pytest.mark.anyio
async def test_list_payments_rejects_bad_issuer(client):
    token = make_token(issuer="wrong-issuer")
    r = await client.get("/api/v1/payments", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401
