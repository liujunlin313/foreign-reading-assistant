"""Idempotently import bundled demo TXT articles into the configured SQLite database."""
from pathlib import Path
import sys

BACKEND = Path(__file__).resolve().parents[1]
if not __package__:
    # A direct script invocation starts with scripts/ on the Python import path.
    sys.path.insert(0, str(BACKEND))

from sqlalchemy import select, text
from app.core.database import SessionLocal, init_db
from app.core.config import settings
from app.models.entities import User, Article
from app.services.article_import import import_article

def main():
    init_db()
    demo = BACKEND.parent / "demo"
    db = SessionLocal()
    try:
        user = db.get(User, settings.default_user_id)
        if user is None:
            user = User(id=settings.default_user_id, username="local")
            db.add(user); db.commit()
        imported = []
        for path in sorted(demo.glob("*.txt")):
            title = path.stem.replace("_", " ")
            existing = db.scalar(select(Article).where(
                Article.user_id == settings.default_user_id, Article.title == title))
            if existing:
                continue
            article, status = import_article(db, settings.default_user_id, {
                "title": title, "content": path.read_text(encoding="utf-8"),
                "source_type": "builtin", "source_name": "LinguaFlow Original Demo · Educational sample",
                "category": "general", "author": "LinguaFlow Editorial Lab",
                "copyright_status": "original_demo"
            })
            imported.append((article.title, status))
        with db.bind.begin() as conn:
            conn.execute(text("INSERT INTO paragraph_fts(paragraph_fts) VALUES('rebuild')"))
        print(f"imported={len(imported)}")
        for title, status in imported:
            print(f"{status}: {title}")
    finally:
        db.close()

if __name__ == "__main__":
    main()
