"""约定文章创建与获取的字段，并描述客户端收到的版本、段落和句子。"""

from datetime import datetime
from pydantic import BaseModel, Field, HttpUrl, ConfigDict
from typing import Literal, Any

class ArticleCreate(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    content: str = Field(min_length=1)
    source_type: Literal["web", "upload", "builtin"] = "upload"
    source_url: str | None = None
    source_name: str | None = None
    language: str = Field(default="en", max_length=12)
    author: str | None = None
    category: str | None = None
    copyright_status: str = "unknown"

class ArticleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    title: str
    language: str = Field(default="en", max_length=12)
    author: str | None = None
    source_url: str | None = None
    source_type: str
    category: str | None = None
    status: str
    source_name: str | None = None
    difficulty_detail: dict = Field(default_factory=dict)
    difficulty_level: int | None = None
    is_archived: bool

class CrawlRequest(BaseModel):
    url: HttpUrl
    save_to_library: bool = True

class CrawlAccepted(BaseModel):
    task_id: str
    status: str = "pending"

class SentenceRead(BaseModel):
    id: str
    sentence_index: int
    content: str
    char_start: int
    char_end: int

class ParagraphRead(BaseModel):
    id: str
    paragraph_index: int
    content: str
    char_start: int
    char_end: int
    sentences: list[SentenceRead] = []

class ArticleContentRead(BaseModel):
    source_name: str | None = None
    article_id: str
    version_id: str
    title: str
    paragraphs: list[ParagraphRead]
    language: str = "en"
    source_url: str | None = None
    license_name: str | None = None
    author: str | None = None
    word_count: int
