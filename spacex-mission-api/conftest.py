"""
conftest.py — shared test fixtures.

Uses SQLite in-memory so tests never touch PostgreSQL.
Redis cache calls are patched to no-ops so no Redis is needed.
"""

import pytest  
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from Database import Base, get_db
from Main import app

_engine = create_engine(
    "sqlite:///./test.db",
    connect_args={"check_same_thread": False},
)
_Session = sessionmaker(autocommit=False, autoflush=False, bind=_engine)


def _override_get_db():
    db = _Session()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(autouse=True)
def reset_db():
    """Create all tables before each test, drop them after."""
    Base.metadata.create_all(bind=_engine)
    yield
    Base.metadata.drop_all(bind=_engine)


@pytest.fixture
def client(reset_db):
    """
    TestClient with:
      - SQLite DB instead of PostgreSQL
      - Redis patched out (cache always misses, writes are no-ops)
      - No lifespan (TestClient without 'with' skips startup/shutdown hooks)
    """
    app.dependency_overrides[get_db] = _override_get_db
    with (
        patch("Routes.cache_get", return_value=None),
        patch("Routes.cache_set"),
        patch("Routes.cache_delete"),
    ):
        yield TestClient(app)
    app.dependency_overrides.clear()
