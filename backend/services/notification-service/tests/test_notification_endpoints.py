import pytest

from tests.conftest import make_token


@pytest.mark.anyio
async def test_list_notifications_requires_auth(client):
    r = await client.get("/api/v1/notifications")
    assert r.status_code == 401


@pytest.mark.anyio
async def test_list_notifications_rejects_bad_issuer(client):
    token = make_token(issuer="wrong-issuer")
    r = await client.get("/api/v1/notifications", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


@pytest.mark.anyio
async def test_unread_count_requires_auth(client):
    r = await client.get("/api/v1/notifications/unread/count")
    assert r.status_code == 401
