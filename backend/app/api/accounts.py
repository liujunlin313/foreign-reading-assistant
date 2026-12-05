"""Cookie sessions and verified email binding/recovery."""
import re
import secrets
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.identity import COOKIE, active_user, current_user_id, digest
from app.models.accounts import AccountChallenge, AccountCredential, LoginSession
from app.models.entities import User, uid
from app.services import account_security as security
from app.services.login_history import record_login
from app.services.avatars import describe as describe_avatar

router = APIRouter(prefix="/auth", tags=["accounts"])
SESSION_SECONDS = 14 * 86400
DUMMY_PASSWORD = security.password_hash(secrets.token_urlsafe(32))


class Login(BaseModel):
    username: str = Field(min_length=3, max_length=40)
    password: str = Field(min_length=10, max_length=128)

    @field_validator("username")
    @classmethod
    def name(cls, value):
        name = value.strip().casefold()
        if not re.fullmatch(r"[\w.-]{3,40}", name):
            raise ValueError("用户名须为 3–40 个字母、数字、点、横线或下划线")
        return name


class Register(Login):
    claim_code: str | None = Field(default=None, max_length=120)


class Email(BaseModel):
    email: str = Field(min_length=3, max_length=254)

    @field_validator("email")
    @classmethod
    def normalize(cls, value):
        email = value.strip().casefold()
        if not re.fullmatch(r"[a-z0-9._%+\-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+", email):
            raise ValueError("邮箱格式无效")
        return email


class BindRequest(Email):
    password: str = Field(min_length=10, max_length=128)


class EmailProof(Email):
    code: str = Field(pattern=r"^[0-9]{8}$")


class Reset(EmailProof):
    new_password: str = Field(min_length=10, max_length=128)


def ip(request):
    return request.client.host if request.client else "local"


def public_user(db, user_id):
    user = db.get(User, user_id)
    credential = db.get(AccountCredential, user_id)
    return {"id": user.id, "username": user.username, "email": credential.verified_email,
            "avatar": describe_avatar(db, user_id)}


def start_session(db, user_id, request, response, action="login"):
    now = int(time.time())
    token = secrets.token_urlsafe(32)
    db.execute(delete(LoginSession).where(LoginSession.expires_at <= now))
    old = request.cookies.get(COOKIE)
    if old:
        db.execute(delete(LoginSession).where(LoginSession.digest == digest(old)))
    db.add(LoginSession(user_id=user_id, digest=digest(token), expires_at=now + SESSION_SECONDS))
    record_login(db, user_id, request, action)
    db.commit()
    request.state.visit_reader = db.get(User, user_id).username
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True, samesite="lax",
                        secure=settings.cookie_secure or request.url.scheme == "https", path="/")
    return {"user": public_user(db, user_id)}


@router.get("/me")
def me(response: Response, db: Session = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    user_id = active_user.get()
    return {"user": public_user(db, user_id) if user_id else None,
            "email_delivery_configured": bool(settings.smtp_host and settings.smtp_from),
            "monitoring_enabled": bool(settings.monitor_credential.get_secret_value())}


@router.post("/register", status_code=201)
def register(payload: Register, request: Request, response: Response, db: Session = Depends(get_db)):
    security.budget(db, "register:" + ip(request), 15, 600)
    try:
        if payload.claim_code:
            try:
                security.consume_challenge(db, "claim:" + settings.default_user_id, payload.claim_code)
            except HTTPException as exc:
                if exc.status_code == 400:
                    raise HTTPException(400, "书库认领码无效或已过期，请在原电脑重新生成") from exc
                raise
            user = db.get(User, settings.default_user_id)
            if not user or db.get(AccountCredential, user.id):
                raise HTTPException(409, "原书库账号已认领或不存在")
            user.username = payload.username
        else:
            user = User(id=uid(), username=payload.username)
            db.add(user)
        db.flush()
        db.add(AccountCredential(user_id=user.id, password_hash=security.password_hash(payload.password)))
        db.flush()
        return start_session(db, user.id, request, response, "register")
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "用户名已使用或原账号已认领") from exc


@router.post("/login")
def login(payload: Login, request: Request, response: Response, db: Session = Depends(get_db)):
    security.budget(db, "login-ip:" + ip(request), 80, 600)
    security.budget(db, "login-name:" + payload.username, 15, 600)
    row = db.scalar(select(AccountCredential).join(User).where(User.username == payload.username))
    valid = security.matches(payload.password, row.password_hash if row else DUMMY_PASSWORD)
    if not row or not valid:
        raise HTTPException(401, "用户名或密码不正确")
    return start_session(db, row.user_id, request, response)


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get(COOKIE)
    if token:
        db.execute(delete(LoginSession).where(LoginSession.digest == digest(token)))
        db.commit()
    response.delete_cookie(COOKIE, path="/", httponly=True, samesite="lax",
                           secure=settings.cookie_secure or request.url.scheme == "https")
    return {"ok": True}


def request_code(db, request, email, purpose, user_id):
    if not settings.smtp_host or not settings.smtp_from:
        raise HTTPException(503, "尚未配置验证邮件发送服务")
    security.budget(db, "mail-ip:" + ip(request), 20, 600)
    security.budget(db, "mail-address:" + purpose + ":" + email, 1, 60)
    if user_id:
        code = f"{secrets.randbelow(100_000_000):08d}"
        key = f"{purpose}:{user_id}:{email}"
        security.make_challenge(db, key, code, 600)
        security.send_email_code(email, purpose, code)
    return {"ok": True}


@router.post("/email/request")
def bind_request(payload: BindRequest, request: Request, db: Session = Depends(get_db)):
    user_id = current_user_id()
    security.budget(db, "binding:" + user_id, 12, 600)
    row = db.get(AccountCredential, user_id)
    if not security.matches(payload.password, row.password_hash):
        raise HTTPException(401, "密码不正确")
    return request_code(db, request, payload.email, "bind", user_id)


@router.post("/email/verify")
def bind_verify(payload: EmailProof, db: Session = Depends(get_db)):
    user_id = current_user_id()
    security.consume_challenge(db, f"bind:{user_id}:{payload.email}", payload.code)
    row = db.get(AccountCredential, user_id)
    # A reset code to the previous mailbox must not survive a rebind.
    if row.verified_email:
        db.execute(delete(AccountChallenge).where(
            AccountChallenge.key == digest(f"reset:{user_id}:{row.verified_email}")))
    row.verified_email = payload.email
    db.get(User, user_id).email = payload.email
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "该邮箱已绑定其他账号") from exc
    return {"ok": True}


@router.post("/password/request")
def reset_request(payload: Email, request: Request, db: Session = Depends(get_db)):
    user_id = db.scalar(select(AccountCredential.user_id).where(AccountCredential.verified_email == payload.email))
    return request_code(db, request, payload.email, "reset", user_id)


@router.post("/password/reset")
def reset_password(payload: Reset, request: Request, db: Session = Depends(get_db)):
    security.budget(db, "reset-verify:" + ip(request), 30, 600)
    row = db.scalar(select(AccountCredential).where(AccountCredential.verified_email == payload.email))
    if not row:
        raise HTTPException(400, "验证码无效或已过期")
    security.consume_challenge(db, f"reset:{row.user_id}:{payload.email}", payload.code)
    replace_password(db, row, payload.new_password)
    return {"ok": True}


def replace_password(db, row, password):
    row.password_hash = security.password_hash(password)
    challenges = [digest("admin-reset:" + row.user_id)]
    if row.verified_email:
        challenges.append(digest(f"reset:{row.user_id}:{row.verified_email}"))
    db.execute(delete(AccountChallenge).where(AccountChallenge.key.in_(challenges)))
    db.execute(delete(LoginSession).where(LoginSession.user_id == row.user_id))
    db.commit()


class AdminRecovery(BaseModel):
    username: str = Field(min_length=3, max_length=40)
    recovery_code: str = Field(min_length=12, max_length=80)
    new_password: str = Field(min_length=10, max_length=128)


@router.post("/password/recover")
def recover_with_admin_code(payload: AdminRecovery, request: Request, db: Session = Depends(get_db)):
    security.budget(db, "admin-recovery:" + ip(request), 30, 600)
    account = db.scalar(select(AccountCredential).join(User).where(User.username == payload.username.strip().casefold()))
    if not account:
        raise HTTPException(400, "恢复码无效或已过期")
    security.consume_challenge(db, "admin-reset:" + account.user_id, payload.recovery_code.strip())
    replace_password(db, account, payload.new_password)
    return {"ok": True}
