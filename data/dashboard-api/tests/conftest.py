import base64
import os
import time

import jwt
import pytest

SECRET = b"dashboard_test_secret_32_bytes!!"
os.environ["JWT_SECRET"] = base64.b64encode(SECRET).decode()
os.environ["JWT_ISSUER"] = "vestia-auth"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def make_token(roles: list[str]) -> str:
    return jwt.encode(
        {"sub": "t@vestia.local", "roles": roles, "iss": "vestia-auth", "exp": int(time.time()) + 600},
        SECRET,
        algorithm="HS256",
    )


class AuthedClient:
    """TestClient qui envoie un JWT ADMIN par défaut."""

    def __init__(self, client: TestClient, token: str):
        self._client = client
        self._headers = {"Authorization": f"Bearer {token}"}

    def __getattr__(self, method):
        call = getattr(self._client, method)

        def wrapper(*args, **kwargs):
            kwargs.setdefault("headers", {}).update(self._headers)
            return call(*args, **kwargs)

        return wrapper


@pytest.fixture
def anonymous_client():
    return TestClient(app)


@pytest.fixture
def client():
    return AuthedClient(TestClient(app), make_token(["ADMIN"]))


@pytest.fixture
def customer_client():
    return AuthedClient(TestClient(app), make_token(["CUSTOMER"]))
