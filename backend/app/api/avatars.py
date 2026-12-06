"""为当前账号选择预设头像或接收上传文件，并从头像存储读取图片。"""

from hashlib import sha256

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.database import get_db
from app.core.identity import current_user_id
from app.models.accounts import AccountAvatar
from app.services import avatars
from app.services.account_security import budget

router = APIRouter(prefix="/auth/avatar", tags=["accounts"])


class Preset(BaseModel):
    preset: int = Field(ge=0, lt=avatars.PRESETS)


@router.put("/preset")
def choose_avatar(payload: Preset, db: Session = Depends(get_db)):
    return avatars.save_choice(db, current_user_id(), str(payload.preset))


@router.put("/image")
async def upload_avatar(request: Request, db: Session = Depends(get_db)):
    user_id = current_user_id()
    budget(db, "avatar:" + user_id, 20, 600)
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > avatars.MAX_BYTES:
            raise HTTPException(413, "头像最大为 4 MB")
        raw.extend(chunk)
    data = await run_in_threadpool(avatars.normalize_image, raw)
    revision = sha256(data).hexdigest()
    if settings.avatar_minio_endpoint:
        try:
            await run_in_threadpool(avatars.put_thumbnail, user_id, revision, data)
        except (OSError, RuntimeError) as exc:
            raise HTTPException(503, "头像存储暂不可用，请稍后重试") from exc
        data = None
    return avatars.save_choice(db, user_id, revision, data)


@router.get("/{owner}/{revision}")
def avatar_image(owner: str, revision: str, db: Session = Depends(get_db)):
    user_id = current_user_id()
    row = db.get(AccountAvatar, user_id)
    if owner != user_id or not row or len(revision) != 64 or revision != row.choice:
        raise HTTPException(404, "头像不存在")
    try:
        data = avatars.get_thumbnail(user_id, revision, row.thumbnail)
    except (OSError, RuntimeError) as exc:
        raise HTTPException(503, "头像暂时无法读取") from exc
    return Response(data, media_type="image/png",
                    headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})
