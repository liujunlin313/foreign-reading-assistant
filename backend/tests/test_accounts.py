from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select

from app.core.config import settings
from app.core.database import get_db
from app.models.entities import User
from app.services import account_security as security


@pytest.fixture
def account_app(db, monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, "init_db", lambda: None)
    monkeypatch.setitem(main.app.dependency_overrides, get_db, lambda: db)
    return main.app


def signup(client, name, **extra):
    return client.post("/api/v1/auth/register", json={"username": name, "password": "private-password1", **extra})


def test_claim_requires_a_local_code_and_is_single_use(account_app, db):
    db.add(User(id=settings.default_user_id, username="local"))
    db.commit()
    security.make_challenge(db, "claim:" + settings.default_user_id, "offline-secret", 900)
    with TestClient(account_app) as client:
        assert client.get("/api/v1/auth/me").json()["user"] is None
        assert client.get("/api/v1/articles").status_code == 401
        assert signup(client, "charlie").json()["user"]["id"] != settings.default_user_id
        assert signup(client, "former-owner", claim_code="wrong").status_code == 400
        assert signup(client, "former-owner", claim_code="offline-secret").json()["user"]["id"] == settings.default_user_id
        assert signup(client, "other-owner", claim_code="offline-secret").status_code == 400


def test_verified_email_resets_password_and_revokes_sessions(account_app, monkeypatch):
    sent = {}
    monkeypatch.setattr(settings, "smtp_from", "reading@example.org")
    monkeypatch.setattr(settings, "smtp_host", "localhost")
    monkeypatch.setattr(security, "send_email_code", lambda email, purpose, code: sent.update({purpose: code}))
    with TestClient(account_app) as laptop, TestClient(account_app) as phone:
        assert signup(laptop, "reader1").status_code == 201
        credentials = {"username":"reader1","password":"private-password1"}
        assert phone.post("/api/v1/auth/login",json=credentials).status_code == 200
        email = {"email": "person@example.org"}
        assert laptop.post("/api/v1/auth/email/request",json={**email,"password":credentials["password"]}).json() == {"ok": True}
        assert laptop.get("/api/v1/auth/me").json()["user"]["email"] is None
        proof = {**email,"code":sent["bind"]}
        assert laptop.post("/api/v1/auth/email/verify",json=proof).status_code == 200
        assert laptop.post("/api/v1/auth/email/verify",json=proof).status_code == 400
        assert phone.get("/api/v1/auth/me").json()["user"]["email"] == email["email"]
        assert phone.post("/api/v1/auth/password/request",json=email).status_code == 200
        reset = {**email,"code":sent["reset"],"new_password":"replacement-password"}
        assert phone.post("/api/v1/auth/password/reset",json=reset).status_code == 200
        assert laptop.get("/api/v1/auth/me").json()["user"] is None
        assert phone.get("/api/v1/auth/me").json()["user"] is None
        assert phone.post("/api/v1/auth/password/reset",json=reset).status_code == 400
        assert laptop.post("/api/v1/auth/login",json=credentials).status_code == 401
        assert laptop.post("/api/v1/auth/login",json={**credentials,"password":reset["new_password"]}).status_code == 200

