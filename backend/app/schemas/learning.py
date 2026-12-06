"""约定词条、复习反馈、阅读进度和批注的对外数据格式。"""

from datetime import datetime, timezone
from pydantic import AliasChoices, BaseModel, Field, field_serializer
from typing import Literal

class VocabularyCreate(BaseModel):
    term: str = Field(min_length=1, max_length=200)
    article_id: str
    version_id: str
    sentence_id: str | None = None
    context_text: str
    contextual_meaning: str | None = None

class VocabularyRead(BaseModel):
    id: str
    term: str
    normalized_term: str = Field(validation_alias=AliasChoices('display_normalized_term', 'normalized_term'))
    language: str = 'en'
    lemma: str | None = None
    definition_language: str | None = None
    base_definition: str | None = None
    lookup_count: int = 0
    mastery_level: int
    status: str
    next_review_at: datetime | None = None

    @field_serializer("next_review_at")
    def serialize_due(self, value):
        return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value

class ReviewSubmit(BaseModel):
    rating: int = Field(ge=0, le=5)

class ProgressUpdate(BaseModel):
    version_id: str
    current_paragraph_id: str | None = None
    scroll_offset: float = Field(default=0, ge=0)
    reading_percent: float = Field(default=0, ge=0, le=100)
    analysis_percent: float = Field(default=0, ge=0, le=100)
    total_reading_seconds: int = Field(default=0, ge=0)

class AnnotationCreate(BaseModel):
    article_id: str
    version_id: str
    paragraph_id: str
    sentence_id: str | None = None
    start_offset: int = Field(ge=0)
    end_offset: int = Field(gt=0)
    annotation_type: Literal["highlight", "underline", "note"]
    color: str | None = None
    content: str = ""

class AnnotationRead(AnnotationCreate):
    id: str
