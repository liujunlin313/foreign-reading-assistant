"""Store the most recently read material separately for each account."""
from alembic import op
from app.models.bookmarks import LastRead

revision = "v008_last_read"
down_revision = "v007_lexemes"
branch_labels = None
depends_on = None


def upgrade():
    LastRead.__table__.create(op.get_bind(), checkfirst=True)


def downgrade():
    LastRead.__table__.drop(op.get_bind(), checkfirst=True)
