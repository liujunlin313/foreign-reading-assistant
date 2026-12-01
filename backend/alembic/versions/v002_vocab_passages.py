"""Preserve selected occurrences in a specific article or book version."""
from alembic import op
from app.models.entities import VocabularyPassage

revision = "v002_vocab_passages"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade():
    VocabularyPassage.__table__.create(op.get_bind(), checkfirst=True)


def downgrade():
    VocabularyPassage.__table__.drop(op.get_bind(), checkfirst=True)

