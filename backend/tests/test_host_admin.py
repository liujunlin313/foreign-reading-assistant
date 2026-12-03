import time

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api.admin import issue_ticket
from app.core.database import get_db
from app.main import app
from app.models.accounts import LoginEvent


def test_host_console_login_history_and_single_use_recovery(db, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, get_db, lambda: db)
    base = "http://127.0.0.1:8780"
    credentials = {"username": "mobile-reader", "password": "private-password1"}
    device = "Mozilla/5.0 (iPhone; CPU iPhone OS) AppleWebKit Mobile Safari/604.1"
    phone = TestClient(app, base_url="https://192.168.8.2:8443", client=("192.168.8.3", 8910),
                       headers={"User-Agent":device})
    admin = TestClient(app, base_url=base)
    assert admin.get("/admin/api/users").status_code == 401
    assert phone.post("/api/v1/auth/register", json=credentials).status_code == 201
    assert phone.get("/admin/api/users").status_code == 404
    assert admin.get("/admin/api/users").status_code == 401
    ticket = issue_ticket(db, "launch", 120)
    assert phone.post("/admin/api/enter", json={"ticket":ticket}).status_code == 404
    assert admin.post("/admin/api/enter", json={"ticket":ticket}).status_code == 200
    assert TestClient(app, base_url=base).post("/admin/api/enter", json={"ticket":ticket}).status_code == 401
    listed = admin.get("/admin/api/users?q=mobile")
    assert listed.headers["cache-control"] == "no-store"
    user, = listed.json()["items"]
    assert set(user) == {"id", "username", "has_password", "latest"}
    assert user["has_password"] and user["latest"]["ip"] == "192.168.8.3"
    assert user["latest"]["device"] == "iPhone · Safari"
    assert user["latest"]["action"] == "register"
    assert phone.post("/api/v1/auth/login", json=credentials).status_code == 200
    path = "/admin/api/users/"+user["id"]
    assert [event["action"] for event in admin.get(path+"/history").json()["items"]] == ["login","register"]
    assert admin.post(path+"/recovery-code", headers={"Origin":"https://other.test"}).status_code == 403
    issued = admin.post(path+"/recovery-code")
    assert issued.headers["cache-control"] == "no-store"
    change = {"username":user["username"], "recovery_code":issued.json()["code"], "new_password":"replacement-password1"}
    assert phone.post("/api/v1/auth/password/recover", json=change).status_code == 200
    assert phone.get("/api/v1/auth/me").json()["user"] is None
    assert phone.post("/api/v1/auth/password/recover", json=change).status_code == 400
    assert phone.post("/api/v1/auth/login", json=credentials).status_code == 401
    assert phone.post("/api/v1/auth/login", json={**credentials, "password":change["new_password"]}).status_code == 200
    assert admin.post("/admin/api/logout").status_code == 200
    assert admin.get(path+"/history").status_code == 401


def test_console_excludes_expired_sessions_and_old_login_metadata(db, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, get_db, lambda: db)
    admin = TestClient(app, base_url="http://localhost")
    expired = issue_ticket(db, "launch", -1)
    assert admin.post("/admin/api/enter", json={"ticket":expired}).status_code == 401
    credentials = {"username":"reader","password":"a-long-enough-password"}
    user = admin.post("/api/v1/auth/register", json=credentials).json()["user"]
    prior = db.scalar(select(LoginEvent).where(LoginEvent.user_id == user["id"]))
    prior.occurred_at = int(time.time()) - 91*86400
    db.commit()
    admin.post("/admin/api/enter", json={"ticket":issue_ticket(db,"launch",120)})
    assert admin.get("/admin/api/users").json()["items"][0]["latest"] is None
    assert admin.get("/admin/api/users/"+user["id"]+"/history").json()["items"] == []
