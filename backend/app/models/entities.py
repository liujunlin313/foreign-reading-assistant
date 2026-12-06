"""定义材料版本、原文段落、个人词条、学习记录及助手任务的持久化关系。"""

import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    String, Text, Integer, Float, Boolean, DateTime, ForeignKey, UniqueConstraint,
    Index, JSON, CheckConstraint
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base

def uid() -> str:
    return str(uuid.uuid4())

def utcnow() -> datetime:
    return datetime.now(timezone.utc)

class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

class User(Base, TimestampMixin):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    username: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    email: Mapped[str | None] = mapped_column(String(255))
    preferences: Mapped[list["UserPreference"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    articles: Mapped[list["Article"]] = relationship(back_populates="owner")

class UserPreference(Base, TimestampMixin):
    __tablename__ = "user_preferences"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    target_exam: Mapped[str] = mapped_column(String(30), default="INTEREST", nullable=False)
    proficiency_level: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    interests: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    preferred_difficulty: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    daily_reading_minutes: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    daily_review_limit: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    user: Mapped["User"] = relationship(back_populates="preferences")
    __table_args__ = (CheckConstraint("proficiency_level BETWEEN 1 AND 5"), CheckConstraint("preferred_difficulty BETWEEN 1 AND 5"))

class Article(Base, TimestampMixin):
    __tablename__ = "articles"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    author: Mapped[str | None] = mapped_column(String(255))
    source_name: Mapped[str | None] = mapped_column(String(255))
    source_url: Mapped[str | None] = mapped_column(Text)
    source_type: Mapped[str] = mapped_column(String(20), default="upload", nullable=False)
    language: Mapped[str] = mapped_column(String(12), default="en", nullable=False)
    category: Mapped[str | None] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(20), default="processing", nullable=False)
    copyright_status: Mapped[str] = mapped_column(String(30), default="unknown", nullable=False)
    license_name: Mapped[str | None] = mapped_column(String(255))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    content_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    current_version_id: Mapped[str | None] = mapped_column(String(36))
    difficulty_level: Mapped[int | None] = mapped_column(Integer)
    difficulty_detail: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    owner: Mapped["User"] = relationship(back_populates="articles")
    versions: Mapped[list["ArticleVersion"]] = relationship(back_populates="article", foreign_keys="ArticleVersion.article_id", cascade="all, delete-orphan")
    __table_args__ = (
        CheckConstraint("difficulty_level IS NULL OR difficulty_level BETWEEN 1 AND 5"),
        Index("ix_articles_user_category", "user_id", "category"),
    )

class PeriodicalTask(Base):
    __tablename__ = "periodical_tasks"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    source_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False)
    lease_until: Mapped[int] = mapped_column(Integer, nullable=False)
    attempt_token: Mapped[str | None] = mapped_column(String(36))
    error: Mapped[str | None] = mapped_column(Text)
    article_id: Mapped[str | None] = mapped_column(ForeignKey("articles.id", ondelete="SET NULL"))


class ArticleVersion(Base):
    __tablename__ = "article_versions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    article_id: Mapped[str] = mapped_column(ForeignKey("articles.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    plain_text: Mapped[str] = mapped_column(Text, nullable=False)
    word_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    paragraph_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    sentence_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    parser_version: Mapped[str] = mapped_column(String(40), default="1.0", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    article: Mapped["Article"] = relationship(back_populates="versions", foreign_keys=[article_id])
    paragraphs: Mapped[list["Paragraph"]] = relationship(back_populates="version", cascade="all, delete-orphan")
    __table_args__ = (UniqueConstraint("article_id", "version_number"),)

class Paragraph(Base):
    __tablename__ = "paragraphs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    version_id: Mapped[str] = mapped_column(ForeignKey("article_versions.id", ondelete="CASCADE"), nullable=False, index=True)
    paragraph_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    char_start: Mapped[int] = mapped_column(Integer, nullable=False)
    char_end: Mapped[int] = mapped_column(Integer, nullable=False)
    section_title: Mapped[str | None] = mapped_column(String(500))
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped["ArticleVersion"] = relationship(back_populates="paragraphs")
    sentences: Mapped[list["Sentence"]] = relationship(back_populates="paragraph", cascade="all, delete-orphan")
    __table_args__ = (
        UniqueConstraint("version_id", "paragraph_index"),
        CheckConstraint("char_start >= 0 AND char_end >= char_start"),
        Index("ix_paragraph_version_order", "version_id", "paragraph_index"),
    )

class Sentence(Base):
    __tablename__ = "sentences"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    paragraph_id: Mapped[str] = mapped_column(ForeignKey("paragraphs.id", ondelete="CASCADE"), nullable=False, index=True)
    sentence_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    char_start: Mapped[int] = mapped_column(Integer, nullable=False)
    char_end: Mapped[int] = mapped_column(Integer, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    paragraph: Mapped["Paragraph"] = relationship(back_populates="sentences")
    __table_args__ = (
        UniqueConstraint("paragraph_id", "sentence_index"),
        CheckConstraint("char_start >= 0 AND char_end >= char_start"),
    )

class Vocabulary(Base, TimestampMixin):
    __tablename__ = "vocabularies"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    term: Mapped[str] = mapped_column(String(200), nullable=False)
    normalized_term: Mapped[str] = mapped_column(String(200), nullable=False)
    part_of_speech: Mapped[str | None] = mapped_column(String(40))
    base_definition: Mapped[str | None] = mapped_column(Text)
    mastery_level: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="learning", nullable=False)
    lookup_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    unqueried_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    review_interval: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ease_factor: Mapped[float] = mapped_column(Float, default=2.5, nullable=False)
    repetition_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    lexical_info: Mapped["VocabularyLexeme | None"] = relationship(lazy="joined", cascade="all, delete-orphan", uselist=False)

    @property
    def lemma(self):
        return self.lexical_info.lemma if self.lexical_info else self.display_normalized_term

    @property
    def definition_language(self):
        return self.lexical_info.definition_language if self.lexical_info else None

    @property
    def language(self):
        if self.lexical_info:
            return self.lexical_info.term_language
        prefix, separator, _ = self.normalized_term.partition(":")
        base = prefix.split("-",1)[0]
        return prefix if separator and 2 <= len(base) <= 3 and base.isalpha() else "en"

    @property
    def display_normalized_term(self):
        return self.normalized_term.split(":", 1)[1] if self.language != "en" else self.normalized_term

    sources: Mapped[list["VocabularySource"]] = relationship(back_populates="vocabulary", cascade="all, delete-orphan")
    reviews: Mapped[list["ReviewRecord"]] = relationship(back_populates="vocabulary", cascade="all, delete-orphan")
    __table_args__ = (
        UniqueConstraint("user_id", "normalized_term"),
        CheckConstraint("mastery_level BETWEEN 0 AND 5"),
        CheckConstraint("ease_factor >= 1.3"),
        Index("ix_vocab_user_due", "user_id", "next_review_at"),
    )

class WordLookupReceipt(Base):
    """Receipts survive removal of the word so a delayed retry cannot recreate it."""
    __tablename__ = "word_lookup_receipts"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    event_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    vocabulary_id: Mapped[str] = mapped_column(String(36), nullable=False)
    location_key: Mapped[str] = mapped_column(String(64), nullable=False)


class WordEncounter(Base):
    __tablename__ = "word_encounters"
    vocabulary_id: Mapped[str] = mapped_column(ForeignKey("vocabularies.id", ondelete="CASCADE"), primary_key=True)
    location_key: Mapped[str] = mapped_column(String(64), primary_key=True)


class VocabularySource(Base):
    __tablename__ = "vocabulary_sources"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    vocabulary_id: Mapped[str] = mapped_column(ForeignKey("vocabularies.id", ondelete="CASCADE"), nullable=False, index=True)
    article_id: Mapped[str] = mapped_column(ForeignKey("articles.id", ondelete="CASCADE"), nullable=False, index=True)
    version_id: Mapped[str] = mapped_column(ForeignKey("article_versions.id", ondelete="CASCADE"), nullable=False)
    sentence_id: Mapped[str | None] = mapped_column(ForeignKey("sentences.id", ondelete="SET NULL"))
    context_text: Mapped[str] = mapped_column(Text, nullable=False)
    contextual_meaning: Mapped[str | None] = mapped_column(Text)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    vocabulary: Mapped["Vocabulary"] = relationship(back_populates="sources")

class ReviewRecord(Base):
    __tablename__ = "review_records"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    vocabulary_id: Mapped[str] = mapped_column(ForeignKey("vocabularies.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    old_interval: Mapped[int] = mapped_column(Integer, nullable=False)
    new_interval: Mapped[int] = mapped_column(Integer, nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    next_review_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    vocabulary: Mapped["Vocabulary"] = relationship(back_populates="reviews")
    __table_args__ = (CheckConstraint("rating BETWEEN 0 AND 5"),)

class ReadingProgress(Base):
    __tablename__ = "reading_progress"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    article_id: Mapped[str] = mapped_column(ForeignKey("articles.id", ondelete="CASCADE"), nullable=False)
    version_id: Mapped[str] = mapped_column(ForeignKey("article_versions.id", ondelete="CASCADE"), nullable=False)
    current_paragraph_id: Mapped[str | None] = mapped_column(ForeignKey("paragraphs.id", ondelete="SET NULL"))
    scroll_offset: Mapped[float] = mapped_column(Float, default=0, nullable=False)
    reading_percent: Mapped[float] = mapped_column(Float, default=0, nullable=False)
    analysis_percent: Mapped[float] = mapped_column(Float, default=0, nullable=False)
    total_reading_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    __table_args__ = (
        UniqueConstraint("user_id", "article_id"),
        CheckConstraint("reading_percent BETWEEN 0 AND 100"),
        CheckConstraint("analysis_percent BETWEEN 0 AND 100"),
    )

class Annotation(Base, TimestampMixin):
    __tablename__ = "annotations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    article_id: Mapped[str] = mapped_column(ForeignKey("articles.id", ondelete="CASCADE"), nullable=False)
    version_id: Mapped[str] = mapped_column(ForeignKey("article_versions.id", ondelete="CASCADE"), nullable=False)
    paragraph_id: Mapped[str] = mapped_column(ForeignKey("paragraphs.id", ondelete="CASCADE"), nullable=False)
    sentence_id: Mapped[str | None] = mapped_column(ForeignKey("sentences.id", ondelete="SET NULL"))
    start_offset: Mapped[int] = mapped_column(Integer, nullable=False)
    end_offset: Mapped[int] = mapped_column(Integer, nullable=False)
    annotation_type: Mapped[str] = mapped_column(String(20), nullable=False)
    color: Mapped[str | None] = mapped_column(String(30))
    content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    __table_args__ = (
        CheckConstraint("start_offset >= 0 AND end_offset > start_offset"),
        Index("ix_annotation_article_version", "article_id", "version_id"),
    )

class AIAnalysis(Base):
    __tablename__ = "ai_analyses"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    article_id: Mapped[str | None] = mapped_column(ForeignKey("articles.id", ondelete="SET NULL"))
    version_id: Mapped[str | None] = mapped_column(ForeignKey("article_versions.id", ondelete="SET NULL"))
    paragraph_id: Mapped[str | None] = mapped_column(ForeignKey("paragraphs.id", ondelete="SET NULL"))
    sentence_id: Mapped[str | None] = mapped_column(ForeignKey("sentences.id", ondelete="SET NULL"))
    analysis_type: Mapped[str] = mapped_column(String(30), nullable=False)
    input_text: Mapped[str] = mapped_column(Text, nullable=False)
    context_text: Mapped[str | None] = mapped_column(Text)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(80), nullable=False)
    result_json: Mapped[dict | list] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="success", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

class KnowledgeNote(Base, TimestampMixin):
    __tablename__ = "knowledge_notes"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    article_id: Mapped[str | None] = mapped_column(ForeignKey("articles.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    note_type: Mapped[str] = mapped_column(String(30), default="general", nullable=False)
    content_json: Mapped[dict | list] = mapped_column(JSON, default=dict, nullable=False)

class AgentTask(Base):
    __tablename__ = "agent_tasks"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    user_input: Mapped[str] = mapped_column(Text, nullable=False)
    intent: Mapped[str | None] = mapped_column(String(100))
    task_plan: Mapped[dict | list] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    final_result: Mapped[dict | list | None] = mapped_column(JSON)
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    steps: Mapped[list["AgentStep"]] = relationship(back_populates="task", cascade="all, delete-orphan")

class AgentStep(Base):
    __tablename__ = "agent_steps"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    task_id: Mapped[str] = mapped_column(ForeignKey("agent_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    step_index: Mapped[int] = mapped_column(Integer, nullable=False)
    tool_name: Mapped[str] = mapped_column(String(100), nullable=False)
    input_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    output_json: Mapped[dict | list | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    task: Mapped["AgentTask"] = relationship(back_populates="steps")
    __table_args__ = (UniqueConstraint("task_id", "step_index"),)

class StudyRecord(Base):
    __tablename__ = "study_records"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    article_id: Mapped[str | None] = mapped_column(ForeignKey("articles.id", ondelete="SET NULL"))
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    reference_id: Mapped[str | None] = mapped_column(String(36))
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    __table_args__ = (Index("ix_study_user_created", "user_id", "created_at"),)


class VocabularyPassage(Base):
    """The offsets are Unicode code points within one versioned paragraph."""
    __tablename__ = "vocabulary_passages"
    ai_definition: Mapped[str | None] = mapped_column(Text)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    vocabulary_id: Mapped[str] = mapped_column(ForeignKey("vocabularies.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(12))
    material_id: Mapped[str] = mapped_column(String(128))
    version_id: Mapped[str] = mapped_column(String(128))
    title: Mapped[str] = mapped_column(String(500))
    section: Mapped[int] = mapped_column(Integer)
    block_no: Mapped[int] = mapped_column(Integer)
    paragraph_id: Mapped[str | None] = mapped_column(String(64))
    start: Mapped[int] = mapped_column(Integer)
    end: Mapped[int] = mapped_column(Integer)
    context_text: Mapped[str] = mapped_column(Text)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (UniqueConstraint("vocabulary_id", "kind", "material_id", "version_id",
                                       "section", "block_no", "start", "end"),)

class VocabularyLexeme(Base):
    __tablename__ = "vocabulary_lexemes"
    vocabulary_id: Mapped[str] = mapped_column(ForeignKey("vocabularies.id", ondelete="CASCADE"), primary_key=True)
    lemma: Mapped[str] = mapped_column(String(200))
    term_language: Mapped[str] = mapped_column(String(20))
    definition_language: Mapped[str | None] = mapped_column(String(20))


class PassageSurface(Base):
    __tablename__ = "passage_surfaces"
    passage_id: Mapped[str] = mapped_column(ForeignKey("vocabulary_passages.id", ondelete="CASCADE"), primary_key=True)
    surface: Mapped[str] = mapped_column(String(200))
