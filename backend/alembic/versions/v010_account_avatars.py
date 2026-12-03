"""Store each reader's chosen identicon or custom thumbnail reference."""
from alembic import op
from app.models.accounts import AccountAvatar

revision = "v010_account_avatars"
down_revision = "v009_account_admin"
branch_labels = None
depends_on = None


def upgrade():
    AccountAvatar.__table__.create(op.get_bind(), checkfirst=True)


def downgrade():
    AccountAvatar.__table__.drop(op.get_bind(), checkfirst=True)
