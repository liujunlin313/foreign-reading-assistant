"""管理学习库连接、请求会话及 SQLite 段落全文索引。"""

from pathlib import Path
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from app.core.config import settings
from app.models.base import Base

url = settings.database_url
if url.startswith("sqlite:///"):
    db_path = url.replace("sqlite:///", "", 1)
    if db_path != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)

connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
engine = create_engine(url, connect_args=connect_args, future=True)

if url.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_connection, _):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def init_db():
    from app.models import accounts, bookmarks, entities, shelf  # register models for CLI and web entry points
    Base.metadata.create_all(bind=engine)
    if engine.dialect.name == "sqlite":
        with engine.begin() as conn:
            conn.exec_driver_sql("""
            CREATE VIRTUAL TABLE IF NOT EXISTS paragraph_fts
            USING fts5(paragraph_id UNINDEXED, article_id UNINDEXED,
                       version_id UNINDEXED, section_title, content,
                       tokenize='unicode61');
            """)
            conn.exec_driver_sql("""
            CREATE TRIGGER IF NOT EXISTS paragraphs_ai AFTER INSERT ON paragraphs BEGIN
              INSERT INTO paragraph_fts(paragraph_id, article_id, version_id, section_title, content)
              SELECT NEW.id, av.article_id, NEW.version_id, COALESCE(NEW.section_title,''), NEW.content
              FROM article_versions av WHERE av.id = NEW.version_id;
            END;
            """)
            conn.exec_driver_sql("""
            CREATE TRIGGER IF NOT EXISTS paragraphs_ad AFTER DELETE ON paragraphs BEGIN
              DELETE FROM paragraph_fts WHERE paragraph_id = OLD.id;
            END;
            """)
            conn.exec_driver_sql("""
            CREATE TRIGGER IF NOT EXISTS paragraphs_au AFTER UPDATE ON paragraphs BEGIN
              DELETE FROM paragraph_fts WHERE paragraph_id = OLD.id;
              INSERT INTO paragraph_fts(paragraph_id, article_id, version_id, section_title, content)
              SELECT NEW.id, av.article_id, NEW.version_id, COALESCE(NEW.section_title,''), NEW.content
              FROM article_versions av WHERE av.id = NEW.version_id;
            END;
            """)
            # Rebuild safely on startup so article_id/version metadata stay in sync.
            conn.exec_driver_sql("INSERT INTO paragraph_fts(paragraph_fts) VALUES('rebuild')")

    # Backfill imported data from earlier versions without reclassifying unchanged rows.
    from sqlalchemy import select, update
    from app.models.entities import Article, ArticleVersion
    from reading_metrics import ENGLISH_METHOD, reading_difficulty
    with SessionLocal.begin() as session:
        pending = session.execute(select(Article.id, Article.current_version_id, Article.difficulty_detail, Article.language)
                                  .where(Article.current_version_id.is_not(None))).all()
        for article_id, version_id, detail, language in pending:
            if (detail or {}).get("method") == (ENGLISH_METHOD if language == "en" else "script_length_v1"):
                continue
            body = session.scalar(select(ArticleVersion.plain_text).where(ArticleVersion.id == version_id))
            if body is not None:
                level, details = reading_difficulty(body, language)
                session.execute(update(Article).where(Article.id == article_id,
                                                      Article.current_version_id == version_id)
                                .values(difficulty_level=level, difficulty_detail=details))
