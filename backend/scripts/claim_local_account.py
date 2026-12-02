"""Issue a short-lived local claim code for the existing single-user collection."""
import secrets

from app.core.config import settings
from app.core.database import SessionLocal, init_db
from app.models.accounts import AccountCredential
from app.models.entities import User
from app.services.account_security import make_challenge


def main():
    init_db()
    with SessionLocal() as db:
        legacy = settings.default_user_id
        if not db.get(User, legacy) or db.get(AccountCredential, legacy):
            raise SystemExit("原账号不存在或已认领")
        code = secrets.token_urlsafe(24)
        make_challenge(db, "claim:" + legacy, code, 900)
        print("注册时输入此一次性认领码（15 分钟内有效）:", code)


if __name__ == "__main__":
    main()
