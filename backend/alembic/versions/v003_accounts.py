"""Separate session credentials from existing reader profiles."""
from alembic import op
from app.models.accounts import AccountChallenge, AccountCredential, LoginSession, RequestBudget

revision = "v003_accounts"
down_revision = "v002_periodical"
branch_labels = None
depends_on = None

tables = [AccountCredential.__table__, LoginSession.__table__, AccountChallenge.__table__, RequestBudget.__table__]


def upgrade():
    for table in tables:
        table.create(op.get_bind(), checkfirst=True)


def downgrade():
    for table in reversed(tables):
        table.drop(op.get_bind(), checkfirst=True)
