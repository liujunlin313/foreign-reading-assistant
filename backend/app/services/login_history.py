"""Keep the device family and the address visible to the login endpoint."""
import ipaddress
import time

from sqlalchemy import delete
from app.models.accounts import LoginEvent

RETENTION = 90 * 86400


def device_label(user_agent):
    ua = user_agent[:1024].lower()
    platforms = (("android", "Android"), ("iphone", "iPhone"), ("ipad", "iPad"),
                 ("windows", "Windows"), ("macintosh", "macOS"), ("linux", "Linux"))
    browsers = (("micromessenger", "微信"), ("qqbrowser", "QQ 浏览器"), ("edg", "Edge"),
                ("firefox/", "Firefox"), ("fxios/", "Firefox"), ("opr/", "Opera"),
                ("crios/", "Chrome"), ("chrome/", "Chrome"), ("safari/", "Safari"))
    platform = next((name for token, name in platforms if token in ua), None)
    browser = next((name for token, name in browsers if token in ua), None)
    return " · ".join(part for part in (platform, browser) if part) or "未识别设备"


def record_login(db, user_id, request, action):
    now = int(time.time())
    try:
        address = str(ipaddress.ip_address(request.client.host))
    except (AttributeError, ValueError):
        address = "未知"
    db.execute(delete(LoginEvent).where(LoginEvent.occurred_at < now - RETENTION))
    db.add(LoginEvent(user_id=user_id, occurred_at=now, ip=address,
                      device=device_label(request.headers.get("user-agent", "")), action=action))
