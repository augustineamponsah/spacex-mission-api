"""
Database.py

Sets up the SQLAlchemy engine (the connection pool to PostgreSQL)
and provides a `get_db` dependency that FastAPI injects into every
route that needs a database session.

How it works:
  1)`create_engine` opens a connection pool to PostgreSQL
  2) `SessionLocal` is a factory — calling it gives you a session
  3) `get_db` is a FastAPI dependency — it opens a session, hands it
     to the route, then closes it automatically when the request ends
  4) `Base` is the parent class all our table models inherit from
"""

from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

from Config import DATABASE_URL

#  Engine 
# pool_pre_ping=True - SQLAlchemy will test connections before using them.
# This prevents errors from stale/dropped connections (common with cloud DBs).
engine = create_engine(DATABASE_URL, pool_pre_ping=True)

# Session factory 
# autocommit=False - we control when to commit (safer, explicit)
# autoflush=False  - don't auto-flush to DB on every query
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

#  Base class 
# All model classes (tables) inherit from this.
Base = declarative_base()


# FastAPI dependency 
def get_db():
    """
    Yields a database session and guarantees it is closed after each request,
    even if an exception occurs. 
    """
    db = SessionLocal()
    try:
        yield db          # hand the session to the route
    finally:
        db.close()        # always close, even on error