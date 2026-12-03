from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import settings
from app.core.database import get_db
from app.main import app
from app.services import avatars


def test_avatar_follows_the_account_across_devices_and_stays_private(db, monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, "init_db", lambda: None)
    monkeypatch.setitem(app.dependency_overrides, get_db, lambda: db)
    monkeypatch.setattr(settings, "avatar_minio_endpoint", "")
    path = "/api/v1/auth/avatar"
    credentials = {"username": "portrait-reader", "password": "private-password1"}
    with TestClient(app) as pc, TestClient(app) as phone, TestClient(app) as guest:
        profile = pc.post("/api/v1/auth/register", json=credentials).json()["user"]
        assert 0 <= profile["avatar"]["preset"] < 10
        assert len({pc.get(f"/assets/account/identicons/{i}.png").content for i in range(10)}) == 10
        assert phone.post("/api/v1/auth/login", json=credentials).json()["user"] == profile
        assert pc.put(path + "/preset", json={"preset": 4}).json()["preset"] == 4
        assert phone.get("/api/v1/auth/me").json()["user"]["avatar"]["preset"] == 4
        assert pc.put(path + "/preset", json={"preset": 10}).status_code == 422
        assert guest.put(path + "/preset", json={"preset": 2}).status_code == 401
        photo = BytesIO()
        Image.new("RGB", (300, 180), "navy").save(photo, "JPEG")
        url = pc.put(path + "/image", content=photo.getvalue()).json()["url"]
        assert phone.get("/api/v1/auth/me").json()["user"]["avatar"]["url"] == url
        result = phone.get(url)
        assert result.headers["content-type"] == "image/png"
        assert Image.open(BytesIO(result.content)).size == (160, 160)
        assert guest.get(url).status_code == 401
        guest.post("/api/v1/auth/register", json={**credentials, "username": "another-reader"})
        assert guest.get(url).status_code == 404
        assert pc.put(path + "/image", content=b"bad photo").status_code == 422
        assert pc.put(path + "/image", content=b"x" * (avatars.MAX_BYTES + 1)).status_code == 413
        monkeypatch.setattr(settings, "avatar_minio_endpoint", "unavailable")
        def fail(*args):
            raise OSError("offline")
        monkeypatch.setattr(avatars, "put_thumbnail", fail)
        assert pc.put(path + "/image", content=photo.getvalue()).status_code == 503
        assert phone.get(url).status_code == 200
        pc.put(path + "/preset", json={"preset": 7})
        assert phone.get(url).status_code == 404
