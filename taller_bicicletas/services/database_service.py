"""Inicializa servicios e infraestructura persistente."""

from pathlib import Path
from sqlalchemy.engine import Engine
from taller_bicicletas.database.session import initialize_database, make_engine


def initialize_storage(path: Path, database_url: str | None = None) -> Engine:
    engine = make_engine(database_url=database_url, database_path=path)
    initialize_database(engine)
    return engine
