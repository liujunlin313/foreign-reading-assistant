"""Track retries and results of imports from the open journal catalogue."""
from alembic import op
import sqlalchemy as sa

revision = "v002_periodical"
down_revision = "v002_vocab_passages"
branch_labels = None
depends_on = None


def upgrade():
    # Releases using metadata-driven 0001 may already have created this table.
    if not sa.inspect(op.get_bind()).has_table("periodical_tasks"):
        op.create_table(
            "periodical_tasks",
            sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("source_id", sa.String(20), primary_key=True),
            sa.Column("status", sa.String(20), nullable=False),
            sa.Column("attempts", sa.Integer(), nullable=False),
            sa.Column("lease_until", sa.Integer(), nullable=False),
            sa.Column("attempt_token", sa.String(36)),
            sa.Column("error", sa.Text()),
            sa.Column("article_id", sa.String(36), sa.ForeignKey("articles.id", ondelete="SET NULL")),
        )


def downgrade():
    op.drop_table("periodical_tasks")

