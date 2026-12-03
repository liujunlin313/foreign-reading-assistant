"""Host-operated account management with a separate, short-lived admin session."""
from pathlib import Path
import secrets
import time

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.identity import digest
from app.models.accounts import AccountCredential, AdminTicket, LoginEvent
from app.models.entities import User
from app.services.account_security import make_challenge
from app.services.login_history import RETENTION

COOKIE = "lingua_host_admin"
COOKIE_PATH = "/admin/api"


def local_host(request: Request, response: Response):
    if request.url.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise HTTPException(404)
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/admin", dependencies=[Depends(local_host)], include_in_schema=False)


def issue_ticket(db, purpose, seconds):
    now = int(time.time())
    token = secrets.token_urlsafe(32)
    db.execute(delete(AdminTicket).where(AdminTicket.expires_at <= now))
    db.add(AdminTicket(digest=digest(token), purpose=purpose, expires_at=now + seconds))
    db.commit()
    return token


def require_admin(request: Request, db: Session = Depends(get_db)):
    token = request.cookies.get(COOKIE, "")
    ticket = db.get(AdminTicket, digest(token)) if len(token) == 43 else None
    if not ticket or ticket.purpose != "session" or ticket.expires_at <= time.time():
        raise HTTPException(401, "管理会话已结束，请在主机运行 admin.ps1")
    return ticket


@router.get("")
def console():
    page = Path(__file__).resolve().parents[1] / "static" / "admin.html"
    return FileResponse(page, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                        "Content-Security-Policy": "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"})


class Exchange(BaseModel):
    ticket: str = Field(min_length=43, max_length=43)


@router.post("/api/enter")
def enter(payload: Exchange, request: Request, response: Response, db: Session = Depends(get_db)):
    used = db.execute(delete(AdminTicket).where(AdminTicket.digest == digest(payload.ticket),
                      AdminTicket.purpose == "launch", AdminTicket.expires_at > int(time.time())))
    if not used.rowcount:
        raise HTTPException(401, "管理入口已使用或过期，请重新运行 admin.ps1")
    previous = request.cookies.get(COOKIE)
    if previous:
        db.execute(delete(AdminTicket).where(AdminTicket.digest == digest(previous), AdminTicket.purpose == "session"))
    token = issue_ticket(db, "session", 1800)
    response.set_cookie(COOKIE, token, path=COOKIE_PATH, max_age=1800, httponly=True,
                        secure=request.url.scheme == "https", samesite="strict")
    return {"ok": True}


private = APIRouter(prefix="/api", dependencies=[Depends(require_admin)])


@private.post("/logout")
def logout(response: Response, ticket: AdminTicket = Depends(require_admin), db: Session = Depends(get_db)):
    db.delete(ticket)
    db.commit()
    response.delete_cookie(COOKIE, path=COOKIE_PATH)
    return {"ok": True}


def event_data(event):
    return {"at": event.occurred_at, "ip": event.ip, "device": event.device, "action": event.action}


@private.get("/users")
def users(q: str = Query("", max_length=80), offset: int = Query(0, ge=0),
          session: AdminTicket = Depends(require_admin), db: Session = Depends(get_db)):
    latest_id = (select(LoginEvent.id).where(LoginEvent.user_id == User.id,
                 LoginEvent.occurred_at >= int(time.time()) - RETENTION)
                 .order_by(LoginEvent.occurred_at.desc(), LoginEvent.id.desc()).limit(1).correlate(User).scalar_subquery())
    name_filter = User.username.contains(q.strip(), autoescape=True)
    stmt = (select(User, AccountCredential.user_id, LoginEvent).outerjoin(AccountCredential, AccountCredential.user_id == User.id)
            .outerjoin(LoginEvent, LoginEvent.id == latest_id).where(name_filter)
            .order_by(User.username, User.id).offset(offset).limit(25))
    return {"expires_at": session.expires_at, "total": db.scalar(select(func.count()).select_from(User).where(name_filter)),
            "items": [{"id": user.id, "username": user.username, "has_password": account is not None,
                       "latest": event_data(event) if event else None} for user, account, event in db.execute(stmt)]}


@private.get("/users/{user_id}/history")
def history(user_id: str, offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    who = db.get(User, user_id)
    if not who:
        raise HTTPException(404, "找不到账号")
    events = db.scalars(select(LoginEvent).where(LoginEvent.user_id == user_id,
                       LoginEvent.occurred_at >= int(time.time()) - RETENTION)
                       .order_by(LoginEvent.occurred_at.desc(), LoginEvent.id.desc()).offset(offset).limit(26)).all()
    return {"username": who.username, "items": [event_data(e) for e in events[:25]], "has_more": len(events) > 25}


@private.post("/users/{user_id}/recovery-code")
def recovery_code(user_id: str, db: Session = Depends(get_db)):
    if not db.get(AccountCredential, user_id):
        raise HTTPException(404, "该账号尚未设置密码")
    code = secrets.token_urlsafe(18)
    make_challenge(db, "admin-reset:" + user_id, code, 600)
    return {"code": code, "valid_minutes": 10}


router.include_router(private)
