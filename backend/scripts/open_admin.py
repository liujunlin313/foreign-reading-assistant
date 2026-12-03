"""Generate a one-time management ticket for the host launcher."""
from app.api.admin import issue_ticket
from app.core.database import SessionLocal


if __name__ == "__main__":
    with SessionLocal() as db:
        print(issue_ticket(db, "launch", 120))
