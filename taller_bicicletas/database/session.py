"""Creación y ciclo de vida de la base SQLite local."""

from pathlib import Path
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from taller_bicicletas.database.base import Base
from taller_bicicletas.database.coordination import CoordinatedSession, coordinator_for
from taller_bicicletas.models import import_models


def make_engine(database_url: str | None = None, database_path: Path | None = None) -> Engine:
    if database_url is None:
        path = database_path or Path.home() / "Documents" / "TallerBicicletas" / "taller_bicicletas.sqlite3"
        path.parent.mkdir(parents=True, exist_ok=True)
        database_url = f"sqlite:///{path.as_posix()}"
    engine = create_engine(database_url, connect_args={"check_same_thread": False} if database_url.startswith("sqlite") else {})
    coordinator_for(engine)
    if database_url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def enable_foreign_keys(connection, _record):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
    return engine


def initialize_database(engine: Engine) -> None:
    import_models()
    Base.metadata.create_all(engine)


def make_session_factory(engine: Engine) -> sessionmaker:
    coordinator = coordinator_for(engine)
    return sessionmaker(bind=engine, class_=CoordinatedSession,
                        coordinator=coordinator, expire_on_commit=False)
