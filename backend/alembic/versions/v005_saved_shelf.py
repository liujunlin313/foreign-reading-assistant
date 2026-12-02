"""Keep each reader's saved books and articles grouped by topic."""
from alembic import op
import sqlalchemy as sa

revision = "v005_saved_shelf"
down_revision = "v004_bookmarks"
branch_labels = None
depends_on = None


def upgrade():
    if not sa.inspect(op.get_bind()).has_table("saved_materials"):
        op.create_table(
            "saved_materials",
            sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("kind", sa.String(12), primary_key=True),
            sa.Column("material_id", sa.String(128), primary_key=True),
            sa.Column("title", sa.String(500), nullable=False),
            sa.Column("topic", sa.String(100), nullable=False),
            sa.Column("language", sa.String(16), nullable=False),
        )


def downgrade():
    op.drop_table("saved_materials")

