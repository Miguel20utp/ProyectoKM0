from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from taller_bicicletas.core.config import Settings
from taller_bicicletas.core.paths import AppPaths
from taller_bicicletas.models.entities import Cliente, Tecnico, TipoBicicleta, MarcaBicicleta, Bicicleta
from taller_bicicletas.services.database_service import initialize_storage


def test_paths_create_all_user_directories(tmp_path: Path):
    paths = AppPaths.create(tmp_path / "Documentos")
    assert paths.root == tmp_path / "Documentos" / "TallerBicicletas"
    for directory in (paths.exportaciones, paths.importaciones, paths.respaldos, paths.reportes, paths.logs):
        assert directory.is_dir()
    assert paths.database.parent == paths.root


def test_sqlite_initialization_and_relational_persistence(tmp_path: Path):
    database = tmp_path / "db" / "test.sqlite3"
    engine = initialize_storage(database)
    with Session(engine) as session:
        session.add_all([Cliente(ced_cliente="100", nom_cliente="Cliente Prueba", email_cliente="prueba@example.invalid"),
                         TipoBicicleta(nom_tipo="Montaña"), MarcaBicicleta(nom_marca="Marca Demo")])
        session.commit()
        bicicleta = Bicicleta(ced_cliente="100", id_tipo=session.scalar(select(TipoBicicleta.id_tipo)),
                              id_marca=session.scalar(select(MarcaBicicleta.id_marca)), col_bici="Azul")
        session.add(bicicleta)
        session.add(Tecnico(ced_tecnico="T-1", nom_tecnico="Técnico Demo"))
        session.commit()
        assert session.scalar(select(Bicicleta)).cliente.nom_cliente == "Cliente Prueba"
        tecnico = session.scalar(select(Tecnico))
        assert tecnico.consecutivo == 1
    assert database.is_file()
    engine.dispose()


def test_settings_read_environment(monkeypatch):
    monkeypatch.setenv("TALLER_LOG_LEVEL", "debug")
    monkeypatch.setenv("TALLER_DATABASE_URL", "sqlite:///custom.db")
    settings = Settings.from_environment()
    assert settings.log_level == "DEBUG"
    assert settings.database_url == "sqlite:///custom.db"
