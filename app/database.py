"""Database engine, session factory and table creation."""

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    """Shared base class for all ORM models."""


def build_engine(database_url: str) -> Engine:
    """Create the database engine."""
    # FastAPI may run a request on a different thread than the
    # one that opened the SQLite connection, so allow that
    return create_engine(
        database_url, connect_args={"check_same_thread": False}
    )


def init_db(engine: Engine) -> None:
    """Create tables if they do not exist yet."""
    # Import here so the model is registered on Base first
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=engine)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    # expire_on_commit=False lets us read rows after commit
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def session_scope(
    factory: sessionmaker[Session],
) -> Iterator[Session]:
    """Yield one session per request and always close it."""
    session = factory()
    try:
        yield session
    finally:
        session.close()
