"""Remember lookups and unique reading positions for each reader."""
import sqlalchemy as sa
from alembic import op
from app.models.entities import WordEncounter, WordLookupReceipt

revision = "v011_word_memory"
down_revision = "v010_account_avatars"
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    columns = {c["name"] for c in sa.inspect(conn).get_columns("vocabularies")}
    for name in ("lookup_count", "unqueried_count"):
        if name not in columns:
            op.add_column("vocabularies", sa.Column(name, sa.Integer(), nullable=False, server_default="0"))
    for model in (WordLookupReceipt, WordEncounter):
        model.__table__.create(conn, checkfirst=True)


def downgrade():
    for model in (WordEncounter, WordLookupReceipt):
        model.__table__.drop(op.get_bind(), checkfirst=True)
    for name in ("unqueried_count", "lookup_count"):
        op.drop_column("vocabularies", name)
