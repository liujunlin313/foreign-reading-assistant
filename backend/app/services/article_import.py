"""清理正文并生成版本、段落、句子和可回指原文的字符位置。"""

from reading_metrics import reading_difficulty
import hashlib
import re
from uuid import UUID, uuid5
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.entities import Article, ArticleVersion, Paragraph, Sentence

def clean_text(value: str) -> str:
    value = value.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    lines = [re.sub(r"[\t\f\v ]+", " ", line).strip() for line in value.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()

def sentences_with_offsets(text: str, base: int, language: str = 'en'):
    # Split terminal punctuation only when followed by whitespace and a likely sentence start.
    closers = "\"'\u2019\u201d)]"
    pattern = re.compile(r"(?<!\bDr)(?<!\bMr)(?<!\bMrs)(?<!\bMs)(?<!\bProf)(?<!\be.g)[.!?](?:[\"'\u2019\u201d)]*)\s+(?=[\"'\u2018\u201c(]*[A-Z0-9])")
    if language != "en":
        pattern = re.compile(r"""[.!?](?:["'”’)]*)\s+(?=\S)""")
    pattern = re.compile("(?:" + pattern.pattern + r")|[。！？؟।]+[”’」』]*")
    start = 0
    for match in pattern.finditer(text):
        end = match.end()
        boundary = match.end() if match.group()[0] in "。！？؟।" else match.start() + 1
        while boundary < len(text) and text[boundary] in closers: boundary += 1
        value = text[start:boundary].strip()
        if value: yield value, base + start + len(text[start:boundary]) - len(text[start:boundary].lstrip()), base + boundary
        start = end
    value = text[start:].strip()
    if value:
        left = len(text[start:]) - len(text[start:].lstrip())
        yield value, base + start + left, base + len(text.rstrip())

def import_article(db: Session, user_id: str, payload: dict, *, commit: bool = True,
                   public_id: str | None = None, public_version: str | None = None):
    content = clean_text(payload["content"])
    if not content: raise ValueError("Article content is empty")
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    identity = (Article.source_url == payload["source_url"] if payload.get("source_url")
                else Article.title == payload["title"])
    same = db.scalar(select(Article).where(Article.user_id == user_id,
                                          Article.content_hash == digest, identity))
    if same and public_id is None: return same, "duplicate"
    if public_id:
        article = db.get(Article, public_id)
    else:
        article = db.scalar(select(Article).where(Article.user_id == user_id, Article.source_url == payload.get("source_url"))) if payload.get("source_url") else None
    action = "updated" if article else "created"
    if article is None:
        article = Article(id=public_id, user_id=user_id, title=payload["title"], source_type=payload.get("source_type", "upload"))
        db.add(article); db.flush()
    for key in ("title", "author", "source_name", "source_url", "category", "language",
                "published_at", "license_name", "copyright_status"):
        if key in payload and payload[key] is not None: setattr(article, key, payload[key])
    number = (db.scalar(select(ArticleVersion.version_number).where(ArticleVersion.article_id == article.id).order_by(ArticleVersion.version_number.desc()).limit(1)) or 0) + 1
    paras = [m for m in re.finditer(r"\S(?:.*?\S)?(?=\n\s*\n|$)", content, re.S)]
    version = ArticleVersion(id=public_version, article_id=article.id, version_number=number, content_hash=digest, plain_text=content,
        word_count=len(content.split()), paragraph_count=len(paras), sentence_count=0)
    db.add(version); db.flush()
    count = 0
    for pi, match in enumerate(paras):
        raw = match.group().strip(); start = match.start() + len(match.group()) - len(match.group().lstrip()); end = start + len(raw)
        paragraph_id = str(uuid5(UUID(public_version), f"p:{pi}")) if public_version else None
        para = Paragraph(id=paragraph_id, version_id=version.id, paragraph_index=pi, content=raw, char_start=start, char_end=end, content_hash=hashlib.sha256(raw.encode()).hexdigest())
        db.add(para); db.flush()
        for si, (text, a, b) in enumerate(sentences_with_offsets(raw, start, article.language)):
            sentence_id = str(uuid5(UUID(paragraph_id), f"s:{si}")) if public_version else None
            db.add(Sentence(id=sentence_id, paragraph_id=para.id, sentence_index=si, content=text, char_start=a, char_end=b, token_count=len(text.split())))
            count += 1
    version.sentence_count = count; article.current_version_id = version.id; article.content_hash = digest; article.status = "ready"
    article.difficulty_level, article.difficulty_detail = reading_difficulty(content, article.language)
    if article.language != "en":
        version.word_count = article.difficulty_detail["word_count"]
    db.flush()
    if commit:
        db.commit()
        db.refresh(article)
    return article, action
