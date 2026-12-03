"""Record sign-ins and scoped access for the host's account console."""
from alembic import op
from app.models.accounts import AdminTicket, LoginEvent

revision = "v009_account_admin"
down_revision = "v008_last_read"
branch_labels = None
depends_on = None


def upgrade():
    for table in (LoginEvent.__table__, AdminTicket.__table__):
        table.create(op.get_bind(), checkfirst=True)


def downgrade():
    for table in (AdminTicket.__table__, LoginEvent.__table__):
        table.drop(op.get_bind(), checkfirst=True)
