"""Private read-only timeline, independent of learner credentials."""
import hmac
from pathlib import Path
import time
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.api.admin import issue_ticket
from app.core.config import settings
from app.core.database import get_db
from app.core.identity import active_user, digest
from app.core.passwords import matches
from app.models.accounts import AdminTicket
from app.services import ai_meter, visit_log
from app.services.account_security import budget

ROOT = "/monitor/admin/activity"
COOKIE = "lingua_monitor"
TTL = 8 * 3600
HEADERS = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
           "Content-Security-Policy": "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"}


def configured(request: Request, response: Response):
    if request.url.scheme != "https" and request.url.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise HTTPException(403, "请从本站 HTTPS 地址或主机本地地址打开监控。")
    if not settings.monitor_credential.get_secret_value():
        raise HTTPException(503, "此主机尚未配置独立监控账号。")
    response.headers.update(HEADERS)


router = APIRouter(prefix=ROOT, dependencies=[Depends(configured)], include_in_schema=False)
reader_events = APIRouter(prefix="/api/v1/reader", include_in_schema=False)


def purpose():
    return "m-" + digest(settings.monitor_credential.get_secret_value())[:10]


def authenticated(request: Request, db: Session = Depends(get_db)):
    token = request.cookies.get(COOKIE, "")
    ticket = db.get(AdminTicket, digest(token)) if len(token) == 43 else None
    if not ticket or ticket.purpose != purpose() or ticket.expires_at <= time.time():
        raise HTTPException(401, "请登录监控台", headers={"Cache-Control":"no-store"})


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=128)


@router.get("")
def page():
    return FileResponse(Path(__file__).resolve().parents[1] / "static/monitor.html", headers=HEADERS)


@router.post("/login")
def login(data: Login, request: Request, response: Response, db: Session = Depends(get_db)):
    budget(db, "monitor-login:" + (request.client.host if request.client else "local"), 15, 600)
    name, encoded = settings.monitor_credential.get_secret_value().split(":", 1)
    password_ok = matches(data.password, encoded)
    if not hmac.compare_digest(digest(data.username), name) or not password_ok:
        raise HTTPException(401, "监控账号或密码不正确", headers={"Cache-Control":"no-store"})
    previous = request.cookies.get(COOKIE, "")
    if previous:
        db.execute(delete(AdminTicket).where(AdminTicket.digest == digest(previous), AdminTicket.purpose == purpose()))
    token = issue_ticket(db, purpose(), TTL)
    response.set_cookie(COOKIE, token, max_age=TTL, path=ROOT, httponly=True, samesite="strict",
                        secure=request.url.scheme == "https")
    return {"ok": True}


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    db.execute(delete(AdminTicket).where(AdminTicket.digest == digest(request.cookies.get(COOKIE, "")),
                                       AdminTicket.purpose == purpose()))
    db.commit()
    response.delete_cookie(COOKIE, path=ROOT, httponly=True, samesite="strict", secure=request.url.scheme == "https")
    return {"ok": True}


@router.get("/events", dependencies=[Depends(authenticated)])
def events(after: int | None = Query(None, ge=0, le=2**63-1), before: int | None = Query(None, gt=0, le=2**63-1)):
    if after is not None and before is not None:
        raise HTTPException(400, "请选择一个日志方向")
    return {"items": visit_log.entries(after, before)}


class ReaderAction(BaseModel):
    event_id: UUID
    action: Literal["open", "page", "chapter", "scroll", "interval", "word"]
    kind: Literal["article", "book"]
    material_id: str = Field(min_length=1, max_length=128)
    title: str = Field(min_length=1, max_length=500)
    version: str = Field(max_length=128)
    section: int = Field(ge=0, le=2**31-1)
    block_no: int = Field(ge=0, le=2**31-1)
    from_section: int | None = Field(default=None, ge=0, le=2**31-1)
    from_block: int | None = Field(default=None, ge=0, le=2**31-1)
    occurred_at: int
    started_at: int | None = None
    term: str | None = Field(default=None, max_length=100)
    definition: str | None = Field(default=None, max_length=4000)


LABELS = {"open":"打开阅读", "page":"翻页", "chapter":"切换章节", "scroll":"滚动到新段落",
          "interval":"阅读时段", "word":"划词释义"}


@reader_events.post("/activity", status_code=204)
def reader_action(data: ReaderAction, request: Request, db: Session = Depends(get_db)):
    if not settings.monitor_credential.get_secret_value():
        return Response(status_code=204)
    if request.headers.get("X-Reader-Guest") == "1" and active_user.get():
        raise HTTPException(409, "登录身份已更改")
    now = int(time.time())
    if not now - visit_log.KEEP_SECONDS <= data.occurred_at <= now + 300:
        raise HTTPException(422, "阅读时间超出范围")
    if data.action == "interval" and (data.started_at is None or
            not now - visit_log.KEEP_SECONDS <= data.started_at <= data.occurred_at):
        raise HTTPException(422, "无效的阅读时段")
    if data.action == "word" and not data.term:
        raise HTTPException(422, "缺少所选词语")
    budget(db, "monitor-activity:" + (request.client.host if request.client else "local"), 900, 60)
    request.state.reader_action = LABELS[data.action]
    fields = data.model_dump(exclude={"event_id", "action"}, exclude_none=True)
    ai_meter.note(**fields, event_key=digest((active_user.get() or "guest") + ":" + str(data.event_id)))
    return Response(status_code=204)
