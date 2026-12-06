"""约定词、句、段和全文分析请求及其结果的字段。"""

from pydantic import BaseModel, Field, ConfigDict, model_validator
from typing import Any

class AnalysisInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    article_id: str | None = None
    version_id: str | None = None

class WordExplainRequest(AnalysisInput):
    term: str = Field(min_length=1, max_length=200)
    sentence_id: str | None = None
    context: str = Field(default="", max_length=16000)
    sentence: str | None = Field(default=None, min_length=1, max_length=8000)
    article_id: str | None = None
    version_id: str | None = None
    target_exam: str = "INTEREST"
    proficiency_level: int = Field(default=3, ge=1, le=5)

class SentenceAnalyzeRequest(AnalysisInput):
    sentence_id: str | None = None
    sentence: str | None = Field(default=None, min_length=1, max_length=8000)
    context: str | None = Field(default=None, max_length=16000)

    @model_validator(mode="after")
    def source_required(self):
        if not self.sentence and not self.sentence_id: raise ValueError("sentence or sentence_id is required")
        return self

class ParagraphAnalyzeRequest(AnalysisInput):
    paragraph_id: str | None = None
    paragraph: str | None = Field(default=None, min_length=1, max_length=16000)
    previous_context: str | None = Field(default=None, max_length=8000)
    next_context: str | None = Field(default=None, max_length=8000)

    @model_validator(mode="after")
    def source_required(self):
        if not self.paragraph and not self.paragraph_id: raise ValueError("paragraph or paragraph_id is required")
        return self

class ArticleSummaryRequest(BaseModel):
    article_id: str
    version_id: str | None = None

class AIAnalysisResult(BaseModel):
    analysis_id: str | None = None
    analysis_type: str
    result: dict[str, Any]
    model_name: str
    prompt_version: str
