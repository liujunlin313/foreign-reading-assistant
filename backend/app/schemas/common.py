"""提供多个路由复用的 ORM 序列化、错误与分页模型。"""

from pydantic import BaseModel, ConfigDict
from typing import Any

class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)

class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict[str, Any] = {}

class APIResponse(BaseModel):
    success: bool = True
    data: Any = None
    error: ErrorDetail | None = None
    request_id: str | None = None

class Page(BaseModel):
    items: list[Any]
    total: int
    page: int = 1
    page_size: int = 20
