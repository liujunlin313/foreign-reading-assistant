"""Persist account bookmarks and idempotent writes from each device."""
from alembic import op
from app.models.bookmarks import Bookmark, BookmarkReceipt

revision = "v004_bookmarks"
down_revision = "v003_accounts"
branch_labels = None
depends_on = None


def upgrade():
    Bookmark.__table__.create(op.get_bind(), checkfirst=True)
    BookmarkReceipt.__table__.create(op.get_bind(), checkfirst=True)


def downgrade():
    BookmarkReceipt.__table__.drop(op.get_bind(), checkfirst=True)
    Bookmark.__table__.drop(op.get_bind(), checkfirst=True)
