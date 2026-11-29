"""Exercise signed token rejection through HTTP without a database connection."""

import time
import asyncio

import httpx
import pytest
from fastapi import Depends, FastAPI
from jose import jwt

from backend.routers import auth
from backend.security import load_jwt_secret

app = FastAPI()
app.include_router(auth.router)


@app.get("/protected")
def protected(user_id: str = Depends(auth._get_user_id)):
    return {"user_id": user_id}


class ASGIClient:
    def request(self, method, path, **kwargs):
        async def send():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                return await client.request(method, path, **kwargs)
        return asyncio.run(send())

    def get(self, path, **kwargs):
        return self.request("GET", path, **kwargs)

    def post(self, path, **kwargs):
        return self.request("POST", path, **kwargs)


client = ASGIClient()


@pytest.mark.parametrize("secret", [None, "", " ", "change-me-in-env-local", "x" * 31])
def test_invalid_key_is_rejected(monkeypatch, secret):
    if secret is None:
        monkeypatch.delenv("JWT_SECRET", raising=False)
    else:
        monkeypatch.setenv("JWT_SECRET", secret)
    with pytest.raises(RuntimeError, match="JWT_SECRET must be configured"):
        load_jwt_secret()


def test_access_and_refresh_round_trip():
    access = auth._make_token("synthetic-user")
    refresh = auth._make_refresh_token("synthetic-user")
    assert client.get("/protected", headers={"Authorization": f"Bearer {access}"}).json() == {"user_id": "synthetic-user"}
    result = client.post("/auth/refresh", json={"refresh_token": refresh})
    assert result.status_code == 200
    assert auth._get_user_id("Bearer " + result.json()["access_token"]) == "synthetic-user"
    assert client.get("/protected", headers={"Authorization": f"Bearer {refresh}"}).status_code == 401
    assert client.post("/auth/refresh", json={"refresh_token": access}).status_code == 401


@pytest.mark.parametrize("purpose", ["access", "refresh"])
@pytest.mark.parametrize("fault", ["exp", "iat", "iss", "sub", "type", "expired", "issuer", "empty_subject", "signature", "malformed"])
def test_invalid_tokens_return_401(purpose, fault):
    payload = {"sub": "synthetic-user", "iss": "whai", "iat": int(time.time()),
               "exp": int(time.time()) + 60, "type": purpose}
    if fault in payload:
        del payload[fault]
    elif fault == "expired":
        payload["exp"] = int(time.time()) - 60
    elif fault == "issuer":
        payload["iss"] = "other-service"
    elif fault == "empty_subject":
        payload["sub"] = " "
    key = "different-signing-key-for-negative-tests" if fault == "signature" else auth.JWT_SECRET
    token = jwt.encode(payload, key, algorithm="HS256")
    if fault == "malformed":
        token = "invalid.token"
    if purpose == "access":
        response = client.get("/protected", headers={"Authorization": f"Bearer {token}"})
    else:
        response = client.post("/auth/refresh", json={"refresh_token": token})
    assert response.status_code == 401
