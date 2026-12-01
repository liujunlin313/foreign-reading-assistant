"""OpenAPI surface for planned endpoints not yet connected to domain services.

These routes intentionally fail closed with 501 until their services are implemented.
Their schemas and paths are nevertheless visible to frontend teams in /docs.
"""
from typing import Any
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

router = APIRouter()

def pending():
    raise HTTPException(status_code=501, detail="接口契约已定义，业务 Service 尚未接入")

class PreferencesUpdate(BaseModel):
    target_exam: str = "CET6"
    proficiency_level: int = Field(3, ge=1, le=5)
    interests: list[str] = []
    preferred_difficulty: int = Field(3, ge=1, le=5)
    daily_reading_minutes: int = Field(30, ge=1, le=600)
    daily_review_limit: int = Field(30, ge=1, le=500)

class ArticleUpdate(BaseModel):
    title: str | None = None
    author: str | None = None
    category: str | None = None
    is_archived: bool | None = None

class NoteCreate(BaseModel):
    title: str
    article_id: str | None = None
    note_type: str = "general"
    content_json: dict[str, Any] = {}

class KnowledgeAsk(BaseModel):
    question: str = Field(min_length=1)
    limit: int = Field(8, ge=1, le=20)

class TaskMessage(BaseModel):
    message: str = Field(min_length=1)

class ConfirmRequest(BaseModel):
    approved: bool
    confirmation_token: str | None = None

class ReviewRequest(BaseModel):
    rating: int = Field(ge=0, le=5)

@router.get("/users/preferences", tags=["users"])
def get_preferences(): pending()
@router.put("/users/preferences", tags=["users"])
def put_preferences(payload: PreferencesUpdate): pending()

@router.put("/articles/{article_id}", tags=["articles"])
def update_article(article_id: str, payload: ArticleUpdate): pending()
@router.delete("/articles/{article_id}", tags=["articles"])
def delete_article(article_id: str): pending()
@router.post("/articles/{article_id}/evaluate", tags=["articles"])
def evaluate_article(article_id: str): pending()
@router.post("/articles/{article_id}/archive", tags=["articles"])
def archive_article(article_id: str): pending()
@router.get("/articles/{article_id}/versions", tags=["articles"])
def article_versions(article_id: str): pending()

@router.get("/crawler/tasks/{task_id}", tags=["crawler"])
def crawler_task(task_id: str): pending()
@router.post("/crawler/tasks/{task_id}/retry", tags=["crawler"])
def retry_crawler_task(task_id: str): pending()

@router.get("/reading/{article_id}", tags=["reading"])
def reading_article(article_id: str): pending()
@router.get("/reading/{article_id}/paragraphs", tags=["reading"])
def reading_paragraphs(article_id: str): pending()
@router.get("/reading/{article_id}/sentences/{sentence_id}", tags=["reading"])
def reading_sentence(article_id: str, sentence_id: str): pending()
@router.get("/reading/{article_id}/progress", tags=["reading"])
def get_reading_progress(article_id: str): pending()
@router.put("/reading/{article_id}/progress", tags=["reading"])
def put_reading_progress(article_id: str, payload: dict[str, Any]): pending()
@router.put("/reading/{article_id}/analysis-progress", tags=["reading"])
def put_analysis_progress(article_id: str, payload: dict[str, Any]): pending()

@router.get("/annotations", tags=["annotations"])
def list_annotations(article_id: str | None = None): pending()
@router.post("/annotations", tags=["annotations"])
def create_annotation(payload: dict[str, Any]): pending()
@router.patch("/annotations/{annotation_id}", tags=["annotations"])
def patch_annotation(annotation_id: str, payload: dict[str, Any]): pending()
@router.delete("/annotations/{annotation_id}", tags=["annotations"])
def delete_annotation(annotation_id: str): pending()

@router.get("/vocabulary/{vocabulary_id}", tags=["vocabulary"])
def vocabulary_detail(vocabulary_id: str): pending()
@router.patch("/vocabulary/{vocabulary_id}", tags=["vocabulary"])
def patch_vocabulary(vocabulary_id: str, payload: dict[str, Any]): pending()
@router.delete("/vocabulary/{vocabulary_id}", tags=["vocabulary"])
def delete_vocabulary(vocabulary_id: str): pending()
@router.get("/vocabulary/{vocabulary_id}/sources", tags=["vocabulary"])
def vocabulary_sources(vocabulary_id: str): pending()
@router.post("/vocabulary/{vocabulary_id}/review", tags=["vocabulary"])
def vocabulary_review(vocabulary_id: str, payload: ReviewRequest): pending()

@router.post("/ai/article-outline", tags=["ai"])
def article_outline(payload: dict[str, Any]): pending()
@router.get("/ai/analyses/{analysis_id}", tags=["ai"])
def get_analysis(analysis_id: str): pending()


@router.post("/agent/tasks/{task_id}/respond", tags=["agent"])
def agent_respond(task_id: str, payload: TaskMessage): pending()
@router.post("/agent/tasks/{task_id}/cancel", tags=["agent"])
def agent_cancel(task_id: str): pending()

@router.get("/search/articles", tags=["search"])
def search_articles(q: str = Query(..., min_length=1), page: int = 1, page_size: int = 20): pending()
@router.get("/search/content", tags=["search"])
def search_content(q: str = Query(..., min_length=1), mode: str = "phrase", limit: int = 20): pending()
@router.get("/search/term-frequency", tags=["search"])
def term_frequency(term: str = Query(..., min_length=1)): pending()
@router.get("/search/contexts", tags=["search"])
def search_contexts(term: str = Query(..., min_length=1)): pending()
@router.get("/search/suggestions", tags=["search"])
def search_suggestions(q: str = ""): pending()

@router.get("/learning/dashboard", tags=["learning"])
def learning_dashboard(): pending()
@router.get("/learning/calendar", tags=["learning"])
def learning_calendar(month: str | None = None): pending()
@router.get("/learning/reviews/today", tags=["learning"])
def today_reviews(): pending()
@router.get("/learning/statistics", tags=["learning"])
def learning_statistics(): pending()
@router.post("/learning/reviews/submit", tags=["learning"])
def submit_review(payload: dict[str, Any]): pending()

@router.get("/knowledge/notes", tags=["knowledge"])
def list_notes(): pending()
@router.post("/knowledge/notes", tags=["knowledge"])
def create_note(payload: NoteCreate): pending()
@router.patch("/knowledge/notes/{note_id}", tags=["knowledge"])
def patch_note(note_id: str, payload: dict[str, Any]): pending()
@router.post("/knowledge/ask", tags=["knowledge"])
def ask_knowledge(payload: KnowledgeAsk): pending()
