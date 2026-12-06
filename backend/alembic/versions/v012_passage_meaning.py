"""Keep the assistant's interpretation alongside its original sentence."""
import sqlalchemy as sa
from alembic import op

revision = "v012_passage_meaning"
down_revision = "v011_word_memory"
branch_labels = None
depends_on = None


def upgrade():
    columns = sa.inspect(op.get_bind()).get_columns("vocabulary_passages")
    if "ai_definition" not in {c["name"] for c in columns}:
        op.add_column("vocabulary_passages", sa.Column("ai_definition", sa.Text()))


def downgrade():
    op.drop_column("vocabulary_passages", "ai_definition")
