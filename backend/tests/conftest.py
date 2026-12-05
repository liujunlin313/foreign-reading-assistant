import pytest
from app.core.config import settings
from app.core.identity import active_user, bind_identity
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.models.base import Base
from app.models import accounts, bookmarks, entities, shelf  # register tables before creating the test database

@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    principal = active_user.set(settings.default_user_id)
    try:
        yield session
    finally:
        active_user.reset(principal)
        session.close()
        engine.dispose()

@pytest.fixture
def trusted_reader_http(monkeypatch):
    """The original reader-contract tests use a known reader. Auth tests use real cookies."""
    from app.main import app
    async def bind_test_reader():
        token = active_user.set(settings.default_user_id)
        try:
            yield
        finally:
            active_user.reset(token)
    monkeypatch.setitem(app.dependency_overrides, bind_identity, bind_test_reader)
