"""Initial LinguaFlow schema: 16 core entities + SQLite FTS5."""
from alembic import op
from app.models.base import Base
from app.models import entities  # noqa: F401

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    # Metadata-driven initial migration keeps constraints and ORM definitions in sync.
    # Later schema changes must use explicit Alembic operations in new revisions.
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)
    if bind.dialect.name == "sqlite":
        op.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS paragraph_fts
        USING fts5(paragraph_id UNINDEXED, article_id UNINDEXED,
                   version_id UNINDEXED, section_title, content,
                   tokenize='unicode61')
        """)
        op.execute("""
        CREATE TRIGGER IF NOT EXISTS paragraphs_ai AFTER INSERT ON paragraphs BEGIN
          INSERT INTO paragraph_fts(paragraph_id, article_id, version_id, section_title, content)
          SELECT NEW.id, av.article_id, NEW.version_id, COALESCE(NEW.section_title,''), NEW.content
          FROM article_versions av WHERE av.id = NEW.version_id;
        END
        """)
        op.execute("""
        CREATE TRIGGER IF NOT EXISTS paragraphs_ad AFTER DELETE ON paragraphs BEGIN
          DELETE FROM paragraph_fts WHERE paragraph_id = OLD.id;
        END
        """)
        op.execute("""
        CREATE TRIGGER IF NOT EXISTS paragraphs_au AFTER UPDATE ON paragraphs BEGIN
          DELETE FROM paragraph_fts WHERE paragraph_id = OLD.id;
          INSERT INTO paragraph_fts(paragraph_id, article_id, version_id, section_title, content)
          SELECT NEW.id, av.article_id, NEW.version_id, COALESCE(NEW.section_title,''), NEW.content
          FROM article_versions av WHERE av.id = NEW.version_id;
        END
        """)
        op.execute("INSERT INTO paragraph_fts(paragraph_fts) VALUES('rebuild')")

def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        op.execute("DROP TRIGGER IF EXISTS paragraphs_ai")
        op.execute("DROP TRIGGER IF EXISTS paragraphs_ad")
        op.execute("DROP TRIGGER IF EXISTS paragraphs_au")
        op.execute("DROP TABLE IF EXISTS paragraph_fts")
    Base.metadata.drop_all(bind=bind)
