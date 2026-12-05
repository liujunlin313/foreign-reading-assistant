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


def test_guest_can_look_up_public_reading_without_personal_learning_access(account_app):
    selection = {"language": "en", "text": "PLOS Biology", "start": 0, "end": 4}
    with TestClient(account_app) as guest:
        lookup = guest.post("/api/v1/dictionary/selection", json=selection)
        assert lookup.status_code == 200
        assert any(row.get("full_form") == "Public Library of Science" for row in lookup.json()["options"])
        assert guest.post("/api/v1/dictionary/selection/bilingual", json={**selection, "lemma":"plos"}).status_code == 401
        assert guest.get("/api/v1/vocabulary").status_code == 401
        assert guest.get("/api/v1/learning/calendar?month=2026-12").status_code == 401


def test_hotspot_sessions_are_host_scoped_and_https_writes_are_same_origin(account_app):
    site = "https://192.168.17.2:8443"
    credentials = {"username": "hotspot-reader", "password": "private-password1"}
    with TestClient(account_app, base_url=site) as pc, TestClient(account_app, base_url=site) as phone:
        response = pc.post("/api/v1/auth/register", headers={"Origin": site}, json=credentials)
        assert response.status_code == 201
        cookie = response.headers["set-cookie"].lower()
        assert "httponly" in cookie and "secure" in cookie and "domain=" not in cookie
        assert pc.get("/api/v1/auth/me").json()["user"]["username"] == "hotspot-reader"
        assert pc.get("https://192.168.17.3:8443/api/v1/auth/me").json()["user"] is None
        assert phone.get("/api/v1/auth/me").json()["user"] is None
        assert phone.post("/api/v1/auth/login", headers={"Origin": site}, json=credentials).status_code == 200
        assert phone.post("/api/v1/auth/logout", headers={"Origin": "http://192.168.17.2:8443"}).status_code == 403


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



def test_readers_cannot_use_another_readers_material_or_agent_task(account_app, db):
    from app.models.entities import AgentTask
    with TestClient(account_app) as first, TestClient(account_app) as second:
        owner = signup(first, "reader-a").json()["user"]
        stranger = signup(second, "reader-b").json()["user"]
        created = first.post("/api/v1/articles", json={"title":"Private notes", "content":"Only the owner reads this."})
        assert created.status_code == 201
        aid = created.json()["id"]
        content = first.get(f"/api/v1/articles/{aid}/content").json()
        paragraph = content["paragraphs"][0]
        sentence = paragraph["sentences"][0]
        assert second.get("/api/v1/articles").json() == []
        assert second.get(f"/api/v1/articles/{aid}/content").status_code == 404
        assert second.post("/api/v1/vocabulary", json={
            "term":"owner","context_text":"only","article_id":aid,
            "version_id":content["version_id"],"sentence_id":sentence["id"]}).status_code == 404
        assert second.post("/api/v1/ai/word-explain", json={"term":"owner","sentence_id":sentence["id"]}).status_code == 404
        db.add(AgentTask(id="owner-task",user_id=owner["id"],user_input="Read",status="pending"))
        db.commit()
        assert second.get("/api/v1/agent/tasks/owner-task").status_code == 404
        assert second.get("/api/v1/users/me",headers={"X-Lingua-User":owner["id"]}).status_code == 409
        assert first.get("/api/v1/users/me").json()["id"] != stranger["id"]


def test_shared_anchors_replay_and_different_devices_conflict(account_app):
    from uuid import uuid4
    endpoint = "/api/v1/sync/bookmarks/book/2600"
    base = {"kind":"book","id":"2600","version_id":"edition1","section":38,"block_no":4,"title":"War and Peace"}
    with TestClient(account_app) as a, TestClient(account_app) as b, TestClient(account_app) as other:
        assert signup(a, "reader1").is_success
        assert signup(other, "reader2").is_success
        assert b.post("/api/v1/auth/login", json={"username":"reader1","password":"private-password1"}).is_success
        initial = {"base_revision":0,"location":base,"event_id":str(uuid4())}
        assert a.put(endpoint,json=initial).json()["revision"] == 1
        same_place = {**initial, "event_id":str(uuid4())}
        assert b.put(endpoint,json=same_place).json() == a.get(endpoint).json()
        assert b.get(endpoint).json()["revision"] == 1
        assert b.get(endpoint).json()["location"]["block_no"] == 4
        second = {"base_revision":1,"location":{**base,"block_no":8},"event_id":str(uuid4())}
        assert b.put(endpoint,json=second).json()["revision"] == 2
        # Replaying an acknowledged duplicate cannot move the reader backwards.
        assert b.put(endpoint,json=same_place).json()["location"]["block_no"] == 8
        different_edition = {**second,"event_id":str(uuid4()),"location":{**second["location"],"version_id":"edition2"}}
        assert a.put(endpoint,json=different_edition).status_code == 409
        assert a.put(endpoint,json=initial).json()["location"]["block_no"] == 8
        stale = a.put(endpoint,json={**initial,"event_id":str(uuid4())})
        assert stale.status_code == 409 and stale.json()["detail"]["revision"] == 2
        assert other.get(endpoint).json() == {"revision":0,"location":None}
