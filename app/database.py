"""Database engine, session factory and table creation."""

from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool


class Base(DeclarativeBase):
    """Shared base class for all ORM models."""


def build_engine(database_url: str) -> Engine:
    """Create an engine with SQLite friendly options."""
    kwargs: dict = {}
    if database_url.startswith("sqlite"):
        # FastAPI may use the connection from another thread
        kwargs["connect_args"] = {"check_same_thread": False}
        if database_url in ("sqlite://", "sqlite:///:memory:"):
            # In memory DBs must share one connection to persist
            kwargs["poolclass"] = StaticPool
    engine = create_engine(database_url, **kwargs)

    if database_url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _sqlite_pragmas(dbapi_conn, _record) -> None:
            # SQLite ships with foreign keys off, turn them on
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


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
