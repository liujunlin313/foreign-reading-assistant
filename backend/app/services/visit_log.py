"""A private, cursor-ordered journal of reader actions, separate from exported reading data."""
from contextlib import closing
import ipaddress
import json
import logging
from pathlib import Path
import re
import sqlite3
import time

from fastapi import Depends, Request, Response
from fastapi.exceptions import RequestValidationError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException

from app.core.config import settings
from app.core.database import get_db
from app.core.identity import active_user
from app.models.entities import User
from app.services.login_history import device_label
from app.services import ai_meter

KEEP_SECONDS = 30 * 86400
ACTIONS = {
    ("GET", "/"): "访问阅读工作台",
    ("POST", "/auth/login"): "登录阅读账号",
    ("POST", "/auth/register"): "注册阅读账号",
    ("POST", "/auth/logout"): "退出阅读账号",
    ("POST", "/articles"): "导入文章",
    ("POST", "/articles/upload"): "上传阅读材料",
    ("GET", "/library/discover"): "联网查找图书",
    ("POST", "/editions/acquire"): "获取外刊",
    ("POST", "/vocabulary/passages"): "收藏生词",
    ("POST", "/vocabulary"): "收藏生词",
    ("GET", "/learning/calendar"): "查看学习日历",
    ("GET", "/learning/reviews/today"): "打开今日复习",
    ("POST", "/learning/reviews/submit"): "提交复习结果",
    ("POST", "/insights/explain"): "结合原文提问",
    ("POST", "/assistant/ask"): "向知阅助手提问",
    ("POST", "/agent/tasks"): "向知阅助手提问",
    ("POST", "/reader/activity"): "阅读行为",
}
RESOURCE_ACTIONS = (
    ("POST", r"/library/books/\d+/acquire", "获取图书"),
    ("PATCH", r"/vocabulary/[^/]+", "修改生词掌握度"),
    ("DELETE", r"/vocabulary/[^/]+", "删除生词"),
    ("PUT", r"/shelf/(book|article)/[^/]+", "加入书架"),
    ("DELETE", r"/shelf/(book|article)/[^/]+", "移出书架"),
)


def initialize():
    path = Path(settings.monitor_database)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("""CREATE TABLE IF NOT EXISTS visits (
            id INTEGER PRIMARY KEY AUTOINCREMENT, at INTEGER NOT NULL, reader TEXT,
            ip TEXT NOT NULL, device TEXT NOT NULL, action TEXT NOT NULL, target TEXT NOT NULL,
            status INTEGER NOT NULL, details TEXT NOT NULL, event_key TEXT UNIQUE)""")
        db.execute("CREATE INDEX IF NOT EXISTS ix_visits_at ON visits(at)")
        db.execute("DELETE FROM visits WHERE at < ?", (int(time.time()) - KEEP_SECONDS,))


def append(reader, ip, device, action, target, status, details, at, event_key):
    now = int(time.time())
    with closing(sqlite3.connect(settings.monitor_database)) as db, db:
        db.execute("DELETE FROM visits WHERE at < ?", (now - KEEP_SECONDS,))
        db.execute("""INSERT INTO visits(at,reader,ip,device,action,target,status,details,event_key)
                      VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(event_key) DO NOTHING""",
                   (at, reader, ip, device, action, target[:500], status, json.dumps(details, ensure_ascii=False),event_key))


def entries(after, before, limit=80):
    since = int(time.time()) - KEEP_SECONDS
    with closing(sqlite3.connect(settings.monitor_database)) as db:
        db.row_factory = sqlite3.Row
        if after is not None:
            rows = db.execute("SELECT * FROM visits WHERE at >= ? AND id > ? ORDER BY id LIMIT ?",
                              (since, after, limit)).fetchall()
        else:
            rows = db.execute("SELECT * FROM visits WHERE at >= ? AND id < ? ORDER BY id DESC LIMIT ?",
                              (since, before if before is not None else 2**63 - 1, limit)).fetchall()[::-1]
        return [{key: (json.loads(row[key]) if key == "details" else row[key])
                 for key in row.keys() if key != "event_key"} for row in rows]


def action_for(request):
    path = request.url.path.removeprefix("/api/v1").rstrip("/") or "/"
    if path == "/" and request.headers.get("sec-fetch-dest", "document") != "document":
        return None
    if request.method == "GET" and path == "/catalog" and request.query_params.get("q", "").strip():
        return "检索公共书架"
    action = ACTIONS.get((request.method, path))
    if action:
        return action
    return next((label for method, pattern, label in RESOURCE_ACTIONS
                 if method == request.method and re.fullmatch(pattern, path)), None)


async def observe(request: Request, response: Response, db: Session = Depends(get_db)):
    if not settings.monitor_credential.get_secret_value() or not (action := action_for(request)):
        yield
        return
    user_id = active_user.get()
    user = db.get(User, user_id) if user_id else None
    reader = user.username if user else None
    started = time.monotonic()
    at = int(time.time())
    trace = {"calls": []}
    token = ai_meter.current.set(trace)
    status = 500
    try:
        yield
        status = response.status_code or getattr(request.scope.get("route"), "status_code", None) or 200
    except HTTPException as exc:
        status = exc.status_code
        if trace.get("question"):
            trace["error"] = exc.detail if status < 500 or status in (502, 503, 504) else "问答服务异常"
        raise
    except RequestValidationError:
        status = 422
        raise
    finally:
        ai_meter.current.reset(token)
        try:
            address = str(ipaddress.ip_address(request.client.host)) if request.client else "未知"
        except ValueError:
            address = "未知"
        target = trace.get("title") or (f"材料 {trace['material_id']}" if trace.get("material_id") else "")
        if not target and str(request.path_params.get("book_id", "")).isdigit():
            target = "书号 " + str(request.path_params["book_id"])
        try:
            if trace.get("question"):
                trace["elapsed_ms"] = round((time.monotonic()-started)*1000)
            if action != "阅读行为" or getattr(request.state, "reader_action", None):
                await run_in_threadpool(append, getattr(request.state, "visit_reader", reader), address,
                                        device_label(request.headers.get("user-agent", "")),
                                        getattr(request.state, "reader_action", action), target, status, trace,
                                        trace.get("occurred_at", at), trace.get("event_key"))
        except sqlite3.Error:
            logging.getLogger(__name__).exception("Could not save the reading activity")
