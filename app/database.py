"""Database setup: the connection, the table and per request sessions.

Words used here:
    engine   SQLAlchemy's connection manager for one database
    session  a unit of work: add, change or delete objects, then commit
"""

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    """Parent class of every table model (see models.py).

    Any class that inherits from Base is registered as a table, which
    is how init_db knows what to create.
    """


def build_engine(database_url: str) -> Engine:
    """Create the engine for a database URL."""
    # SQLite normally lets only the thread that opened a connection use
    # it. FastAPI may run a request on another thread, so allow that.
    # Each request still gets its own session (see session_scope).
    return create_engine(
        database_url, connect_args={"check_same_thread": False}
    )


def init_db(engine: Engine) -> None:
    """Create any missing tables. Existing tables are left untouched.

    Note: this cannot add a column to a table that already exists. In
    development, delete vehicles.db. In production, use a migration
    tool such as Alembic.
    """
    # Importing models registers the Vehicle class on Base first.
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=engine)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Return a factory that makes new sessions on this engine."""
    # autoflush=False: nothing is sent to the database until commit.
    # expire_on_commit=False: an object's values stay readable after
    # commit, so a route can return the vehicle it just saved.
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def session_scope(
    factory: sessionmaker[Session],
) -> Iterator[Session]:
    """Give out one session and always close it afterwards.

    Used by get_db in main.py. "yield" hands the session to the route;
    the code after it runs once the request is finished.
    """
    session = factory()
    try:
        yield session
    finally:
        # finally runs even if the request raised an error.
        session.close()
