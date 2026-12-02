from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from sqlalchemy import select, text, or_
from reading_terms import vocabulary_key
from app.core.database import get_db
from app.core.config import settings
from app.core.identity import active_user, current_user_id
from app.models.catalog import PublicRevision
from app.services.catalog_access import visible_articles, can_read
from app.models.entities import User, Article, ArticleVersion, Paragraph, Sentence, Vocabulary, VocabularySource, AgentTask, ReadingProgress
from app.models.entities import AIAnalysis
from app.agent.deepseek import DeepSeekClient, DeepSeekError
from app.schemas.article import ArticleCreate, ArticleRead, CrawlRequest, CrawlAccepted, ArticleContentRead, ParagraphRead
from app.schemas.learning import VocabularyCreate, VocabularyRead, ProgressUpdate, AnnotationCreate
from app.schemas.ai import WordExplainRequest, SentenceAnalyzeRequest, ParagraphAnalyzeRequest
from app.services.article_import import import_article
import uuid, hashlib

router = APIRouter()

def ensure_user(db: Session):
    user = db.get(User, current_user_id())
    if user is None:
        user = User(id=current_user_id(), username="local")
        db.add(user); db.commit()
    return user

@router.get("/system/health")
def health():
    return {"success": True, "data": {"status": "ok", "service": "linguaflow"}}

@router.get("/system/ai-health")
def ai_health():
    return {"success": bool(settings.deepseek_api_key), "data": {"configured": bool(settings.deepseek_api_key),
            "model": settings.deepseek_model}, "error": None if settings.deepseek_api_key else
            {"code": "AI_NOT_CONFIGURED", "message": "DEEPSEEK_API_KEY 未配置"}}

@router.get("/users/me")
def get_me(db: Session = Depends(get_db)):
    u = ensure_user(db)
    return {"id": u.id, "username": u.username, "email": u.email}

@router.get("/articles", response_model=list[ArticleRead])
def list_articles(q: str | None = None, title: str | None = None, category: str | None = None,
                  db: Session = Depends(get_db), difficulty_min: int | None = None,
                  difficulty_max: int | None = None):
    ensure_user(db)
    stmt = select(Article).where(visible_articles(current_user_id()), Article.status == "ready",
                                 Article.is_archived.is_(False))
    term = (title or q or "").strip()
    if term:
        stmt = stmt.where(Article.title.ilike(f"%{term}%"))
    if category and category.strip():
        stmt = stmt.where(Article.category == category.strip())
    if difficulty_min is not None: stmt = stmt.where(Article.difficulty_level >= difficulty_min)
    if difficulty_max is not None: stmt = stmt.where(Article.difficulty_level <= difficulty_max)
    return db.scalars(stmt.order_by(Article.created_at.desc())).all()

@router.post("/articles", response_model=ArticleRead, status_code=201)
def create_article(payload: ArticleCreate, db: Session = Depends(get_db)):
    ensure_user(db)
    article, _ = import_article(db, current_user_id(), payload.model_dump())
    return article

@router.post("/articles/upload", response_model=ArticleRead, status_code=201)
async def upload_article(request: Request, title: str | None = None, filename: str = "article.txt",
                         author: str | None = None, source_name: str | None = None,
                         category: str | None = None, db: Session = Depends(get_db)):
    """Import UTF-8 TXT, DOCX or text-based PDF from raw request bytes."""
    from pathlib import PurePath
    import io
    raw = await request.body()
    if len(raw) > 20 * 1024 * 1024:
        raise HTTPException(413, "文件超过 20 MB 限制")
    suffix = PurePath(filename).suffix.lower()
    resolved_title = (title or PurePath(filename).stem or "Imported article").strip()
    if suffix in (".txt", ".text"):
        try:
            content = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise HTTPException(400, "TXT 文件必须使用 UTF-8 编码")
    elif suffix == ".docx":
        try:
            from docx import Document
            doc = Document(io.BytesIO(raw))
            content = "\n\n".join(p.text.strip() for p in doc.paragraphs if p.text.strip())
        except Exception as exc:
            raise HTTPException(400, f"无法读取 DOCX 文件：{exc}")
    elif suffix == ".pdf":
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(raw))
            content = "\n\n".join((page.extract_text() or "").strip() for page in reader.pages).strip()
        except Exception as exc:
            raise HTTPException(400, f"无法读取 PDF 文件：{exc}")
        if not content:
            raise HTTPException(422, "PDF 未提取到文字。若为扫描版 PDF，请先进行 OCR 后再导入。")
    else:
        raise HTTPException(400, "仅支持 .docx、.pdf、.txt 文件")
    if not content.strip():
        raise HTTPException(422, "文档正文为空，无法导入")
    ensure_user(db)
    article, _ = import_article(db, current_user_id(), {
        "title": resolved_title, "content": content, "author": author,
        "source_name": source_name or "本地文档导入", "category": category or "general",
        "source_type": "upload"
    })
    return article


@router.get("/articles/search")
def search_articles(q: str, source_name: str | None = None, difficulty_min: int | None = None, difficulty_max: int | None = None, limit: int = 20, db: Session = Depends(get_db), language: str | None = None):
    ensure_user(db)
    query = q.strip()
    if not query or len(query) > 200 or not 1 <= limit <= 100:
        raise HTTPException(422, "请输入 1–200 个字符，结果上限为 100")
    # Quote each word as FTS data so punctuation and operators in a title are literal.
    phrase = " AND ".join('"' + token.replace('"', '""') + '"' for token in query.split())
    rows = db.execute(text("""
        SELECT f.article_id, f.content FROM paragraph_fts AS f
        JOIN articles AS a ON a.current_version_id = f.version_id
        WHERE paragraph_fts MATCH :phrase AND (a.user_id = :user OR EXISTS (SELECT 1 FROM public_articles p WHERE p.article_id = a.id)) AND NOT a.is_archived
        ORDER BY bm25(paragraph_fts) LIMIT :cap
    """), {"phrase": phrase, "user": current_user_id(), "cap": limit * 10}).mappings().all()
    snippets = {}
    for row in rows:
        hits = snippets.setdefault(row["article_id"], [])
        if len(hits) < 3:
            hits.append(row["content"])
    stmt = select(Article).where(
        visible_articles(current_user_id()), Article.status == "ready", Article.is_archived.is_(False),
        or_(Article.id.in_(snippets.keys()), Article.title.icontains(query, autoescape=True)),
    )
    if language: stmt = stmt.where(Article.language == language)
    if source_name: stmt = stmt.where(Article.source_name == source_name)
    if difficulty_min is not None: stmt = stmt.where(Article.difficulty_level >= difficulty_min)
    if difficulty_max is not None: stmt = stmt.where(Article.difficulty_level <= difficulty_max)
    articles = db.scalars(stmt.order_by(Article.title, Article.id).limit(limit)).all()
    return {"articles": [{"id": a.id, "title": a.title, "language": a.language, "source_name": a.source_name, "source_url": a.source_url,
                          "difficulty_level": a.difficulty_level, "paragraphs": snippets.get(a.id, [])}
                         for a in articles], "total": len(articles)}


@router.get("/articles/{article_id}/content", response_model=ArticleContentRead)
def article_content(article_id: str, db: Session = Depends(get_db), version: str | None = None):
    article = db.scalar(select(Article).where(Article.id == article_id, visible_articles(active_user.get())))
    if not article: raise HTTPException(404, "文章不存在")
    version = db.get(ArticleVersion, version or article.current_version_id)
    if version is None or version.article_id != article.id:
        raise HTTPException(404, "未找到指定文章版本")
    paras = db.scalars(select(Paragraph).where(Paragraph.version_id == version.id).order_by(Paragraph.paragraph_index)).all()
    snapshot = db.get(PublicRevision, version.id)
    meta = snapshot.attribution if snapshot else {}
    return {"article_id": article.id, "version_id": version.id, "title": meta.get("title", article.title),
            "paragraphs": [{"id": p.id, "paragraph_index": p.paragraph_index, "content": p.content,
                            "char_start": p.char_start, "char_end": p.char_end,
                            "sentences": [{"id": s.id, "sentence_index": s.sentence_index, "content": s.content,
                                           "char_start": s.char_start, "char_end": s.char_end}
                                          for s in db.scalars(select(Sentence).where(Sentence.paragraph_id == p.id).order_by(Sentence.sentence_index)).all()]}
                           for p in paras],
            "word_count": version.word_count, "language": article.language, "source_url": meta.get("source_url", article.source_url),
            "license_name": meta.get("license_name", article.license_name), "author": meta.get("author", article.author),
            "source_name": meta.get("source_name", article.source_name)}


class ReadingProgressPayload(__import__("pydantic").BaseModel):
    current_paragraph_id: str | None = None
    scroll_offset: float = 0
    reading_percent: float = 0
    total_reading_seconds: int = 0

@router.get("/reading/{article_id}/progress")
def get_progress(article_id: str, db: Session = Depends(get_db)):
    ensure_user(db)
    row = db.scalar(select(ReadingProgress).where(
        ReadingProgress.user_id == current_user_id(),
        ReadingProgress.article_id == article_id))
    if row is None:
        return {"article_id": article_id, "reading_percent": 0, "scroll_offset": 0,
                "current_paragraph_id": None, "total_reading_seconds": 0}
    return {"article_id": article_id, "reading_percent": row.reading_percent,
            "scroll_offset": row.scroll_offset, "current_paragraph_id": row.current_paragraph_id,
            "total_reading_seconds": row.total_reading_seconds, "updated_at": row.updated_at}

@router.put("/reading/{article_id}/progress")
def put_progress(article_id: str, payload: ReadingProgressPayload, db: Session = Depends(get_db)):
    ensure_user(db)
    article = db.scalar(select(Article).where(Article.id == article_id, visible_articles(active_user.get())))
    if article is None:
        raise HTTPException(404, "文章不存在")
    version = db.get(ArticleVersion, article.current_version_id)
    if payload.current_paragraph_id:
        paragraph = db.get(Paragraph, payload.current_paragraph_id)
        if paragraph is None or paragraph.version_id != version.id:
            raise HTTPException(400, "阅读位置不属于当前文章版本")
    row = db.scalar(select(ReadingProgress).where(
        ReadingProgress.user_id == current_user_id(), ReadingProgress.article_id == article_id))
    if row is None:
        row = ReadingProgress(user_id=current_user_id(), article_id=article_id, version_id=version.id)
        db.add(row)
    row.version_id = version.id
    row.current_paragraph_id = payload.current_paragraph_id
    row.scroll_offset = max(0, payload.scroll_offset)
    row.reading_percent = min(100, max(0, payload.reading_percent))
    row.total_reading_seconds = max(row.total_reading_seconds or 0, payload.total_reading_seconds or 0)
    db.commit()
    return {"saved": True, "article_id": article_id, "reading_percent": row.reading_percent}

@router.post("/crawler/fetch", response_model=CrawlAccepted, status_code=202)
def crawler_fetch(payload: CrawlRequest, db: Session = Depends(get_db)):
    from app.api.periodicals import acquire_url
    if not payload.save_to_library:
        raise HTTPException(422, "在线获取当前仅支持保存到文章库")
    return acquire_url(str(payload.url), db)

@router.get("/vocabulary", response_model=list[VocabularyRead])
def list_vocabulary(db: Session = Depends(get_db)):
    return db.scalars(select(Vocabulary).where(Vocabulary.user_id == current_user_id())).all()

def verify_source(db, article_id=None, version_id=None, paragraph_id=None, sentence_id=None):
    """Resolve a supplied passage upwards and enforce ownership and internal consistency."""
    def require(value):
        if not value:
            raise HTTPException(404, "原文位置不存在")
    if sentence_id:
        sentence = db.get(Sentence, sentence_id)
        require(sentence and (not paragraph_id or sentence.paragraph_id == paragraph_id))
        paragraph_id = sentence.paragraph_id
    if paragraph_id:
        paragraph = db.get(Paragraph, paragraph_id)
        require(paragraph and (not version_id or paragraph.version_id == version_id))
        version_id = paragraph.version_id
    if version_id:
        edition = db.get(ArticleVersion, version_id)
        require(edition and (not article_id or edition.article_id == article_id))
        article_id = edition.article_id
    if article_id:
        article = db.get(Article, article_id)
        require(can_read(db, article, current_user_id()))


@router.post("/vocabulary", status_code=201)
def add_vocabulary(payload: VocabularyCreate, db: Session = Depends(get_db)):
    verify_source(db, payload.article_id, payload.version_id, sentence_id=payload.sentence_id)
    normalized = vocabulary_key(payload.term, db.get(Article, payload.article_id).language)
    item = db.scalar(select(Vocabulary).where(Vocabulary.user_id == current_user_id(),
                                               Vocabulary.normalized_term == normalized))
    if item is None:
        item = Vocabulary(user_id=current_user_id(), term=payload.term.strip(), normalized_term=normalized)
        db.add(item); db.flush()
    source = VocabularySource(vocabulary_id=item.id, article_id=payload.article_id,
        version_id=payload.version_id, sentence_id=payload.sentence_id, context_text=payload.context_text,
        contextual_meaning=payload.contextual_meaning)
    db.add(source); db.commit()
    return {"id": item.id, "term": item.term, "source_id": source.id, "persisted": True}

async def _run_analysis(kind, text_value, context, db, article_id=None, version_id=None,
                        paragraph_id=None, sentence_id=None, target_exam="INTEREST",
                        proficiency_level=3):
    verify_source(db, article_id, version_id, paragraph_id, sentence_id)
    if not settings.deepseek_api_key:
        raise HTTPException(503, "DEEPSEEK_API_KEY 未配置")
    from app.services.analysis import AnalysisService
    analyzer = AnalysisService(db, DeepSeekClient())
    try:
        if kind == "word":
            return await analyzer.explain_word(
                text_value, context or "", context or "", target_exam=target_exam,
                proficiency_level=proficiency_level, article_id=article_id,
                version_id=version_id, sentence_id=sentence_id)
        if kind == "sentence":
            return await analyzer.analyze_sentence(text_value, context, article_id=article_id, sentence_id=sentence_id)
        return await analyzer.analyze_paragraph(text_value, context, article_id=article_id, paragraph_id=paragraph_id)
    except DeepSeekError as exc:
        raise HTTPException(503, str(exc)) from exc
    except (KeyError, ValueError, TypeError) as exc:
        db.rollback(); raise HTTPException(502, str(exc)) from exc

@router.post("/ai/word-explain")
async def word_explain(payload: WordExplainRequest, db: Session = Depends(get_db)):
    sentence = payload.sentence or payload.context
    if payload.sentence_id:
        row = db.get(Sentence, payload.sentence_id)
        if not row: raise HTTPException(404, "Sentence not found")
        sentence = row.content
    return await _run_analysis("word", payload.term, sentence, db, payload.article_id,
                               payload.version_id, sentence_id=payload.sentence_id,
                               target_exam=payload.target_exam,
                               proficiency_level=payload.proficiency_level)

@router.post("/ai/sentence-analyze")
async def sentence_analyze(payload: SentenceAnalyzeRequest, db: Session = Depends(get_db)):
    sentence = payload.sentence
    if payload.sentence_id:
        row = db.get(Sentence, payload.sentence_id)
        if not row: raise HTTPException(404, "Sentence not found")
        sentence = row.content
    return await _run_analysis("sentence", sentence, payload.context, db, article_id=payload.article_id, sentence_id=payload.sentence_id)

@router.post("/ai/paragraph-analyze")
async def paragraph_analyze(payload: ParagraphAnalyzeRequest, db: Session = Depends(get_db)):
    paragraph = payload.paragraph
    if payload.paragraph_id:
        row = db.get(Paragraph, payload.paragraph_id)
        if not row: raise HTTPException(404, "Paragraph not found")
        paragraph = row.content
    context = f"Previous: {payload.previous_context or ''}\nNext: {payload.next_context or ''}"
    return await _run_analysis("paragraph", paragraph, context, db, article_id=payload.article_id, paragraph_id=payload.paragraph_id)

@router.post("/ai/article-summary")
async def article_summary(payload: dict, db: Session = Depends(get_db)):
    if not settings.deepseek_api_key: raise HTTPException(503, "DEEPSEEK_API_KEY 未配置")
    from app.services.analysis import AnalysisService
    try: return await AnalysisService(db, DeepSeekClient()).summarize_article(payload.get("article_id", ""), payload.get("version_id"))
    except (ValueError, KeyError, TypeError) as exc: raise HTTPException(400, str(exc)) from exc

