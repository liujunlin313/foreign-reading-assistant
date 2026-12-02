"""Keep canonical headwords and the distinct original spelling of each saved passage."""
from alembic import op
from sqlalchemy import inspect
from app.models.entities import PassageSurface, VocabularyLexeme

revision="v007_lexemes"
down_revision="v006_public_catalog"
branch_labels=None
depends_on=None


def upgrade():
    conn=op.get_bind()
    for table in (VocabularyLexeme.__table__,PassageSurface.__table__):
        if not inspect(conn).has_table(table.name):
            table.create(conn)


def downgrade():
    for name in ("passage_surfaces","vocabulary_lexemes"):
        op.drop_table(name)

