"""Same-origin access to the paginated book service used by the CLI."""
import httpx
from fastapi import APIRouter, HTTPException, Query
from app.core.config import settings
from app.core.identity import current_user_id

router = APIRouter(prefix="/library", tags=["library"])


async def library_get(path, **params):
    query = {key: value for key, value in params.items() if value is not None}
    try:
        async with httpx.AsyncClient(base_url=settings.library_base_url, timeout=20, trust_env=False) as client:
            response = await client.get(path, params=query)
        if response.status_code != 200:
            raise HTTPException(response.status_code, response.json().get("error", "书库请求失败"))
        return response.json()
    except httpx.RequestError as exc:
        raise HTTPException(503, "书库服务未连接，请启动 library/reader.ps1 serve") from exc
    except ValueError as exc:
        raise HTTPException(502, "书库返回了无效响应") from exc


@router.get("/books")
async def books(q: str = Query("", max_length=200), offset: int = Query(0, ge=0),
                limit: int = Query(30, ge=1, le=200), difficulty_min: int = Query(0, ge=0, le=5),
                difficulty_max: int = Query(5, ge=1, le=5), language: str = Query("", max_length=16)):
    return await library_get("/books", q=q, offset=offset, limit=limit,
                             difficulty_min=difficulty_min, difficulty_max=difficulty_max, language=language or None)


@router.get("/books/{book_id}/contents")
async def contents(book_id: int, version: str | None = None):
    return await library_get(f"/books/{book_id}/contents", version=version)


@router.get("/books/{book_id}/read")
async def read(book_id: int, version: str | None = None, section: int = Query(0, ge=0),
               offset: int = Query(0, ge=0), limit: int = Query(30, ge=1, le=200)):
    return await library_get(f"/books/{book_id}/read", version=version, section=section, offset=offset, limit=limit)


@router.get("/discover")
async def discover(q: str = Query(min_length=1, max_length=150), language: str = Query("", pattern=r"^(?:[a-z]{2,3})?$"),
                   limit: int = Query(6, ge=1, le=20)):
    return await library_get("/books/discover", q=q, language=language, limit=limit)


@router.post("/books/{book_id}/acquire")
async def acquire(book_id: int):
    current_user_id()
    if not 1 <= book_id <= 2147483647:
        raise HTTPException(422, "书号无效")
    try:
        async with httpx.AsyncClient(base_url=settings.library_base_url, timeout=120, trust_env=False) as client:
            response = await client.post("/books/acquire", json={"query": str(book_id)})
        data = response.json()
        if response.status_code != 200:
            raise HTTPException(response.status_code, data.get("error") or "未能获取这部公版书")
        return data
    except httpx.RequestError as exc:
        raise HTTPException(503, "书库未能及时响应，请重新打开或重试获取") from exc
    except ValueError as exc:
        raise HTTPException(502, "书库响应无效") from exc
