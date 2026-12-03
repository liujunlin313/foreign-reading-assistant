"""Account portraits. Only re-encoded thumbnails leave the image decoder."""
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from contextlib import contextmanager

from fastapi import HTTPException
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy.dialects.sqlite import insert

from app.core.config import settings
from app.models.accounts import AccountAvatar

PRESETS = 10
MAX_BYTES = 4 * 1024 * 1024
BUCKET = "reader-avatars"


def describe(db, user_id):
    row = db.get(AccountAvatar, user_id)
    default = int.from_bytes(sha256(user_id.encode()).digest()[:4], "big") % PRESETS
    choice = row.choice if row else str(default)
    if len(choice) == 1 and choice.isdecimal():
        return {"preset": int(choice), "url": f"/assets/account/identicons/{choice}.png"}
    return {"preset": None, "url": f"/api/v1/auth/avatar/{user_id}/{choice}"}


def save_choice(db, user_id, choice, thumbnail=None):
    record = insert(AccountAvatar).values(user_id=user_id, choice=choice, thumbnail=thumbnail)
    db.execute(record.on_conflict_do_update(index_elements=["user_id"],
               set_={"choice": record.excluded.choice, "thumbnail": record.excluded.thumbnail}))
    db.commit()
    db.expire_all()
    return describe(db, user_id)


def normalize_image(raw):
    try:
        with Image.open(BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as source:
            if source.width * source.height > 16_000_000:
                raise HTTPException(413, "图片分辨率过高，请先缩小图片")
            image = ImageOps.fit(ImageOps.exif_transpose(source).convert("RGBA"), (160, 160),
                                 method=Image.Resampling.LANCZOS)
            # Strip EXIF, ICC profiles, location and any metadata inherited from source.
            image.info.clear()
            target = BytesIO()
            image.save(target, format="PNG")
            return target.getvalue()
    except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise HTTPException(422, "请选择可以打开的 PNG、JPEG 或 WebP 图片") from exc


@lru_cache(maxsize=1)
def object_store():
    from minio import Minio
    from urllib3 import PoolManager, Retry, Timeout
    return Minio(settings.avatar_minio_endpoint, settings.avatar_minio_user,
                 settings.avatar_minio_password.get_secret_value(), secure=settings.avatar_minio_tls,
                 region="us-east-1", http_client=PoolManager(timeout=Timeout(connect=2, read=5),
                 retries=Retry(total=1, backoff_factor=0.1)))


@contextmanager
def storage_request():
    from minio.error import MinioException
    from urllib3.exceptions import HTTPError
    try:
        yield
    except (MinioException, HTTPError, ValueError) as exc:
        raise OSError("Avatar object store unavailable") from exc


def put_thumbnail(user_id, revision, data):
    """The database points to an immutable object only after its upload succeeds."""
    from minio.error import S3Error
    with storage_request():
        store = object_store()
        if not store.bucket_exists(BUCKET):
            try:
                store.make_bucket(BUCKET)
            except S3Error as exc:
                if exc.code != "BucketAlreadyOwnedByYou":
                    raise
        store.put_object(BUCKET, f"{user_id}/{revision}.png", BytesIO(data), len(data), content_type="image/png")


def get_thumbnail(user_id, revision, inline):
    if inline is not None:
        return inline
    if not settings.avatar_minio_endpoint:
        raise OSError("Avatar store is not configured")
    with storage_request():
        response = object_store().get_object(BUCKET, f"{user_id}/{revision}.png")
        try:
            data = response.read()
            if sha256(data).hexdigest() != revision:
                raise OSError("Avatar checksum mismatch")
            return data
        finally:
            response.close()
            response.release_conn()
