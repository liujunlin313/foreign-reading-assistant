"""Resolve the session once and bind it to this request, including sync worker threads."""
import hashlib
import re
import time
from contextvars import ContextVar
from urllib.parse import urlsplit

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.accounts import LoginSession
from app.models.entities import User

COOKIE = "lingua_session"
active_user: ContextVar[str | None] = ContextVar("lingua_user", default=None)


def current_user_id() -> str:
    user = active_user.get()
    if user is None:
        raise HTTPException(401, "请先登录")
    return user


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def session_user(request: Request, db: Session = Depends(get_db)) -> str | None:
    token = request.cookies.get(COOKIE)
    if not token or len(token) > 128:
        return None
    # The reader can spend time waiting on the book service. Release the identity
    # connection before the route runs, and let FastAPI run this lookup in a worker.
    query = (select(LoginSession.user_id, User.username)
             .join(User, User.id == LoginSession.user_id)
             .where(LoginSession.digest == digest(token), LoginSession.expires_at > time.time()))
    with db.get_bind().connect() as connection:
        row = connection.execute(query).first()
    if row:
        request.state.visit_reader = row.username
        return row.user_id
    return None


async def bind_identity(request: Request, user: str | None = Depends(session_user)):
    path = request.url.path.rstrip("/")
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        if origin and (urlsplit(origin).netloc.lower() != request.headers.get("host", "").lower()
                       or urlsplit(origin).scheme != request.url.scheme):
            raise HTTPException(403, "跨站写入请求无效")
    expected = request.headers.get("X-Lingua-User")
    if expected and expected != user:
        raise HTTPException(409, "此标签页的登录身份已更改，请刷新")
    public_read = request.method in {"GET", "HEAD"} and (path == "/api/v1/catalog" or path.startswith("/api/v1/catalog/")
                  or re.fullmatch(r"/api/v1/articles/[^/]+/(?:content|translations)", path))
    public_reader_tool = request.method == "POST" and path in {"/api/v1/dictionary/selection", "/api/v1/reading/speech", "/api/v1/reader/activity"}
    public = (public_read or public_reader_tool or path.startswith("/api/v1/auth/") or path.startswith("/api/v1/library/")
              or path in {"/api/v1/editions/languages", "/api/v1/editions/search", "/api/v1/system/health", "/api/v1/system/ai-health", "/api/v1/dictionary",
                          "/api/v1/periodicals/search", "/api/v1/system/presence"})
    if path.startswith("/api/v1/") and not public and not user:
        raise HTTPException(401, "请先登录")
    bound = active_user.set(user)
    try:
        yield
    finally:
        active_user.reset(bound)
