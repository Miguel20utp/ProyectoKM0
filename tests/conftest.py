import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from taller_bicicletas.database.session import (
    initialize_database,
    make_engine,
    make_session_factory,
)


@pytest.fixture
def session_factory(tmp_path):
    """Provide an initialized, isolated SQLite database for one test."""
    engine = make_engine(database_path=tmp_path / "test.sqlite3")
    initialize_database(engine)
    try:
        yield make_session_factory(engine)
    finally:
        engine.dispose()
