"""Password hashing, one-time codes and bounded public account requests."""
import hashlib
import hmac
import secrets
import smtplib
import ssl
import time
from email.message import EmailMessage

from fastapi import HTTPException
from sqlalchemy import delete, update
from sqlalchemy.dialects.sqlite import insert

from app.core.config import settings
from app.core.identity import digest
from app.models.accounts import AccountChallenge, RequestBudget


def password_hash(value: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    key = hashlib.scrypt(value.encode("utf-8"), salt=salt, n=32768, r=8, p=1, maxmem=67108864)
    return salt.hex() + "." + key.hex()


def matches(secret: str, encoded: str) -> bool:
    return hmac.compare_digest(encoded, password_hash(secret, bytes.fromhex(encoded.split(".")[0])))


def budget(db, key, maximum, window):
    now = int(time.time())
    db.execute(delete(RequestBudget).where(RequestBudget.expires_at <= now))
    start = insert(RequestBudget).values(key=digest(key), count=1, expires_at=now + window)
    allowed = db.execute(start.on_conflict_do_update(index_elements=["key"],
                         set_={"count": RequestBudget.count + 1}, where=RequestBudget.count < maximum))
    db.commit()
    if not allowed.rowcount:
        raise HTTPException(429, "请求过于频繁，请稍后再试")


def make_challenge(db, key: str, code: str, lifetime: int):
    record = insert(AccountChallenge).values(key=digest(key), digest=password_hash(code),
                                            expires_at=int(time.time()) + lifetime, attempts=0)
    db.execute(record.on_conflict_do_update(index_elements=["key"], set_={
        "digest": record.excluded.digest, "expires_at": record.excluded.expires_at, "attempts": 0}))
    db.commit()


def consume_challenge(db, key: str, code: str):
    row = db.get(AccountChallenge, digest(key))
    if row and row.expires_at > int(time.time()) and row.attempts < 5:
        predicate = (AccountChallenge.key == row.key, AccountChallenge.digest == row.digest,
                     AccountChallenge.attempts < 5, AccountChallenge.expires_at > int(time.time()))
        if matches(code, row.digest):
            if db.execute(delete(AccountChallenge).where(*predicate)).rowcount:
                return
        else:
            db.execute(update(AccountChallenge).where(*predicate).values(attempts=AccountChallenge.attempts+1))
    db.commit()
    raise HTTPException(400, "验证码无效或已过期")


def send_email_code(email: str, purpose: str, code: str):
    if not settings.smtp_host or not settings.smtp_from:
        raise HTTPException(503, "尚未配置验证邮件发送服务")
    if settings.smtp_security == "local" and (settings.smtp_host not in {"127.0.0.1", "::1", "localhost"} or settings.smtp_username):
        raise HTTPException(503, "明文本地邮件仅适用于无密码的回环测试服务器")
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = email
    action = "绑定邮箱" if purpose == "bind" else "重置密码"
    message["Subject"] = "外刊阅读助手 · " + action
    message.set_content(f"你的{action}验证码为 {code}，10 分钟内有效。若非本人操作，可忽略此邮件。")
    try:
        if settings.smtp_security == "ssl":
            connection = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=10,
                                          context=ssl.create_default_context())
        else:
            connection = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10)
        with connection as sender:
            if settings.smtp_security == "starttls":
                sender.starttls(context=ssl.create_default_context())
            if settings.smtp_username:
                sender.login(settings.smtp_username, settings.smtp_password.get_secret_value())
            sender.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        raise HTTPException(503, "验证邮件暂时无法送达，请稍后再试") from exc
