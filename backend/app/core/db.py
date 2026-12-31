from collections.abc import Iterator

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


_url = get_settings().db_url
_is_sqlite = _url.startswith("sqlite")
engine = create_engine(
    _url,
    pool_pre_ping=True,
    # Supabase's transaction pooler does not support prepared statements.
    connect_args={"check_same_thread": False} if _is_sqlite else {"prepare_threshold": None},
)
SessionLocal = sessionmaker(engine, expire_on_commit=False)

if _is_sqlite:

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA busy_timeout=5000")


def init_db() -> None:
    from app.models import tables  # noqa: F401  registers the tables

    Base.metadata.create_all(engine)
    if not _is_sqlite:
        # Supabase exposes the public schema through its REST API. RLS with no policies
        # denies the anon key, while this backend connects as the table owner.
        with engine.begin() as conn:
            for name in Base.metadata.tables:
                conn.execute(text(f'ALTER TABLE "{name}" ENABLE ROW LEVEL SECURITY'))


def get_db() -> Iterator[Session]:
    with SessionLocal() as db:
        yield db
