"""Add the shared catalogue, immutable source credits and durable collection jobs."""
from alembic import op
import sqlalchemy as sa

revision = "v006_public_catalog"
down_revision = "v005_saved_shelf"
branch_labels = None
depends_on = None


def upgrade():
    db = sa.inspect(op.get_bind())
    if not db.has_table("public_articles"):
        op.create_table("public_articles",
            sa.Column("article_id", sa.String(36), sa.ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("provider", sa.String(40), nullable=False), sa.Column("language", sa.String(16), nullable=False),
            sa.Column("external_id", sa.String(128), nullable=False), sa.Column("translation_group", sa.String(200)),
            sa.UniqueConstraint("provider", "language", "external_id"))
        op.create_index("ix_public_articles_translation_group", "public_articles", ["translation_group"])
    if not db.has_table("public_revisions"):
        op.create_table("public_revisions",
            sa.Column("version_id", sa.String(36), sa.ForeignKey("article_versions.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("attribution", sa.JSON, nullable=False), sa.Column("retrieved_at", sa.String(40), nullable=False))
    if not db.has_table("catalog_jobs"):
        op.create_table("catalog_jobs", sa.Column("provider", sa.String(40), primary_key=True),
            sa.Column("language", sa.String(16), primary_key=True), sa.Column("status", sa.String(20), nullable=False),
            sa.Column("next_run", sa.Integer, nullable=False), sa.Column("lease_token", sa.String(36)),
            sa.Column("attempts", sa.Integer, nullable=False), sa.Column("last_success", sa.Integer),
            sa.Column("error", sa.Text), sa.Column("result", sa.JSON))


def downgrade():
    for table in ("catalog_jobs", "public_revisions", "public_articles"):
        op.drop_table(table)
