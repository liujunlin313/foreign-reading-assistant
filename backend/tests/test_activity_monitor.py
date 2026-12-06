import time
import uuid

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.agent.deepseek import DeepSeekClient
from app.api.monitor import ROOT
from app.core.config import settings
from app.core.database import get_db
from app.core.identity import digest
from app.core.passwords import password_hash
from app.main import app
from app.models.base import Base
from app.services import visit_log


@pytest.fixture
def monitor(db, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "monitor_credential", SecretStr(digest("monitor-test")+":"+password_hash("sample-secret")))
    monkeypatch.setattr(settings, "monitor_database", str(tmp_path / "events.db"))
    monkeypatch.setitem(app.dependency_overrides, get_db, lambda: db)
    visit_log.initialize()
    client = TestClient(app, base_url="http://127.0.0.1",client=("192.0.2.23",12345))
    assert client.post(ROOT+"/login", json={"username":"monitor-test","password":"sample-secret"}).is_success
    return client


def test_reader_releases_learning_connection_before_waiting_on_library(monitor, monkeypatch, tmp_path):
    from app.api import library

    engine = create_engine("sqlite:///" + str(tmp_path / "learning.sqlite"), pool_size=1, max_overflow=0,
                           pool_timeout=0.2, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)

    def session():
        with Session(engine) as db:
            yield db

    async def library_response(path, **params):
        # Even a one-connection pool can serve another user during the book fetch.
        assert engine.pool.checkedout() == 0
        with engine.connect() as other:
            assert other.scalar(select(1)) == 1
        return {"sections": []}

    monkeypatch.setitem(app.dependency_overrides, get_db, session)
    monkeypatch.setattr(library, "library_get", library_response)
    try:
        assert monitor.post("/api/v1/auth/register", json={
            "username":"pool-reader", "password":"sample-reader-password"}).is_success
        assert monitor.get("/api/v1/library/books/2600/contents").is_success
        assert monitor.get("/").is_success
        rows = visit_log.entries(None, None)
        assert any(row["action"] == "访问阅读工作台" and row["reader"] == "pool-reader" for row in rows)
    finally:
        engine.dispose()


def test_access_identity_idle_and_durable_cursor(monitor):
    url = ROOT+"/events"
    reader = TestClient(app,base_url="http://127.0.0.1",client=("192.0.2.41",4000))
    assert reader.get(url).status_code == 401
    assert reader.get("/api/v1/system/health").is_success
    assert monitor.get(url).json()["items"] == []
    reader.get("/")
    row, = monitor.get(url).json()["items"]
    assert row["reader"] is None and row["ip"] == "192.0.2.41"
    credentials={"username":"a-reader","password":"learning-secret"}
    reader.post("/api/v1/auth/register",json=credentials).raise_for_status()
    assert reader.get(url).status_code==401
    assert reader.post(ROOT+"/login",json=credentials).status_code==401
    assert TestClient(app,base_url="http://192.0.2.4").get(ROOT).status_code==403
    mark={"event_id":str(uuid.uuid4()),"action":"interval","kind":"book","material_id":"42","title":"Reader",
          "version":"v1","section":1,"block_no":30,"occurred_at":int(time.time()),"started_at":int(time.time())-12}
    for _ in range(2):
        assert reader.post("/api/v1/reader/activity",json=mark).status_code==204
    rows=monitor.get(url,params={"after":row["id"]}).json()["items"]
    assert [x["action"] for x in rows]==["注册阅读账号","阅读时段"]
    assert all(x["reader"]=="a-reader" for x in rows)
    assert rows[-1]["target"]=="Reader" and rows[-1]["details"]["block_no"]==30
    assert monitor.get(url,params={"after":rows[-1]["id"]}).json()["items"]==[]
    assert monitor.get(url,params={"before":rows[0]["id"]}).json()["items"]==[row]
    visit_log.initialize()
    assert len(monitor.get(url).json()["items"])==3
    monitor.post(ROOT+"/logout").raise_for_status()
    assert monitor.get(url).status_code==401


def test_ai_question_reply_timings_and_actual_or_missing_usage(monitor, monkeypatch):
    monkeypatch.setattr(settings,"deepseek_api_key","fixture")
    usage={"prompt_tokens":23,"completion_tokens":8,"total_tokens":31}
    async def complete(self,messages,tools):
        return {"choices":[{"message":{"content":'{"answer":"The library.","citations":[1]}'}}],"usage":usage.copy()}
    monkeypatch.setattr(DeepSeekClient,"_complete",complete)
    monitor.post("/api/v1/auth/register",json={"username":"learner","password":"example-password"}).raise_for_status()
    item=monitor.post("/api/v1/articles",json={"title":"Example","content":"The library is open. It welcomes readers."}).json()
    passage={"kind":"article","id":item["id"],"block_no":0}
    for path,payload in [("/assistant/ask",{"message":"What is It?","passage":passage}),
                          ("/insights/explain",{**passage,"question":"What is It?"})]:
        result=monitor.post("/api/v1"+path,json=payload)
        assert result.status_code==200 and result.json()["answer"]=="The library."
        row=monitor.get(ROOT+"/events").json()["items"][-1]
        details=row["details"]
        assert row["target"]=="Example" and details["question"]=="What is It?" and details["answer"]=="The library."
        call,=details["calls"]
        assert call["total_tokens"]==usage.get("total_tokens") and details["elapsed_ms"]>=0 and call["ms"]>=0
        usage.clear()

    monkeypatch.setattr(settings, "deepseek_api_key", "")
    offline = monitor.post("/api/v1/insights/explain", json={**passage,"question":"What does It mean?"})
    assert offline.json()["mode"] == "source_only"
    last = monitor.get(ROOT+"/events").json()["items"][-1]["details"]
    assert last["calls"] == [] and last["answer"] == offline.json()["answer"]


@pytest.mark.asyncio
async def test_usage_keeps_each_model_call_in_a_tool_chain(monkeypatch):
    from app.services import ai_meter
    client = DeepSeekClient(api_key="fixture")
    outputs = iter([{"total_tokens":11}, {"prompt_tokens":4,"completion_tokens":6,"total_tokens":10}])
    async def complete(messages, tools):
        return {"choices":[{}], "usage":next(outputs)}
    monkeypatch.setattr(client, "_complete", complete)
    record = {"calls":[]}
    token = ai_meter.current.set(record)
    try:
        await client.chat([])
        await client.chat([])
    finally:
        ai_meter.current.reset(token)
    assert [call["total_tokens"] for call in record["calls"]] == [11, 10]
    assert record["calls"][0]["prompt_tokens"] is None
