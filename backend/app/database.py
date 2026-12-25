"""SQLAlchemy engine, session factory, and declarative base."""
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import get_settings

settings = get_settings()

connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, connect_args=connect_args)
# Note: several models (e.g. Highway.states) use Postgres-specific column
# types (ARRAY, native UUID/ENUM), so Postgres is the supported target —
# SQLite is not a drop-in fallback for this schema.

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    """FastAPI dependency yielding a scoped DB session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database_connection() -> None:
    """Verify PostgreSQL is reachable without exposing connection details."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        raise RuntimeError(
            "Cannot connect to PostgreSQL; verify DATABASE_URL and that the database is running."
        ) from None