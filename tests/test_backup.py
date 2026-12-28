import sqlite3
import shutil
import gc
from contextlib import closing
from pathlib import Path
import subprocess
import sys

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from taller_bicicletas.backups.backup_service import BackupError, BackupService
from taller_bicicletas.database.coordination import DatabaseMaintenanceError, coordinator_for
from taller_bicicletas.core.single_instance import SingleInstanceGuard, lock_path_for_database
from taller_bicicletas.models.entities import Cliente


def _add_client(factory, cedula, name):
    with factory() as session:
        session.add(Cliente(ced_cliente=cedula, nom_cliente=name, email_cliente=f"{cedula}@example.invalid"))
        session.commit()


def _names(factory):
    with factory() as session:
        return list(session.scalars(select(Cliente.nom_cliente).order_by(Cliente.nom_cliente)))


def _raw_live_state(path):
    assert path.is_file()
    with closing(sqlite3.connect(path)) as connection:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        names = [row[0] for row in connection.execute("SELECT nom_cliente FROM cliente ORDER BY nom_cliente")]
    return integrity, names


def test_create_backup_validates_and_generates_unique_names(session_factory, tmp_path):
    engine = session_factory.kw["bind"]
    _add_client(session_factory, "1", "Cliente uno")
    service = BackupService(engine, tmp_path / "Respaldos")
    first = service.create_backup()
    second = service.create_backup()
    assert first.path.is_file() and first.valid
    assert first.path.suffix == ".db"
    assert first.path != second.path
    assert service.validate(first.path).size > 0


def test_list_backups_is_newest_first_and_omits_invalid_files(session_factory, tmp_path):
    service = BackupService(session_factory.kw["bind"], tmp_path / "Respaldos")
    older = service.create_backup()
    newer = service.create_backup()
    (tmp_path / "Respaldos" / "vacio.db").write_bytes(b"")
    (tmp_path / "Respaldos" / "not_sqlite.db").write_bytes(b"texto")
    items = service.list_backups()
    assert [item.path for item in items] == [newer.path, older.path]
    assert [item.created_at for item in items] == sorted((newer.created_at, older.created_at), reverse=True)


@pytest.mark.parametrize("contents", [b"", b"esto no es sqlite"])
def test_validate_rejects_empty_and_non_sqlite_files(session_factory, tmp_path, contents):
    target = tmp_path / "invalid.db"
    target.write_bytes(contents)
    with pytest.raises(BackupError):
        BackupService(session_factory.kw["bind"], tmp_path / "Respaldos").validate(target)


def test_validate_rejects_damaged_and_wrong_schema_databases(session_factory, tmp_path):
    service = BackupService(session_factory.kw["bind"], tmp_path / "Respaldos")
    damaged = tmp_path / "damaged.db"
    damaged.write_bytes(b"SQLite format 3\x00" + b"x" * 100)
    with pytest.raises(BackupError):
        service.validate(damaged)
    wrong = tmp_path / "wrong.db"
    with sqlite3.connect(wrong) as connection:
        connection.execute("CREATE TABLE unrelated (id INTEGER)")
    with pytest.raises(BackupError, match="tablas"):
        service.validate(wrong)


def test_restore_creates_safety_copy_preserves_old_backups_and_reconnects(session_factory, tmp_path):
    engine = session_factory.kw["bind"]
    service = BackupService(engine, tmp_path / "Respaldos")
    _add_client(session_factory, "1", "Antes")
    selected = service.create_backup()
    _add_client(session_factory, "2", "Después")
    restored = service.restore(selected.path, confirmed=True)
    assert restored.valid
    assert _names(session_factory) == ["Antes"]
    assert selected.path.exists()
    safety = list((tmp_path / "Respaldos").glob("km0_seguridad_*.db"))
    assert len(safety) == 1
    with Session(engine) as session:
        assert session.scalar(select(Cliente.nom_cliente)) == "Antes"


def test_cancelled_restore_does_not_modify_database_or_create_safety_copy(session_factory, tmp_path):
    _add_client(session_factory, "1", "Se conserva")
    service = BackupService(session_factory.kw["bind"], tmp_path / "Respaldos")
    backup = service.create_backup()
    with pytest.raises(BackupError, match="confirmación"):
        service.restore(backup.path, confirmed=False)
    assert _names(session_factory) == ["Se conserva"]
    assert not list((tmp_path / "Respaldos").glob("km0_seguridad_*.db"))


def test_restore_failure_before_replace_keeps_database_and_safety_backup(session_factory, tmp_path, monkeypatch):
    engine = session_factory.kw["bind"]
    service = BackupService(engine, tmp_path / "Respaldos")
    _add_client(session_factory, "1", "Original")
    selected = service.create_backup()
    _add_client(session_factory, "2", "También original")
    original_copy = service._copy_database

    def fail_target_copy(source, destination):
        if destination.parent == service.database_path.parent and destination.name.startswith(".km0_restore_"):
            raise sqlite3.OperationalError("simulated restore failure")
        return original_copy(source, destination)

    monkeypatch.setattr(service, "_copy_database", fail_target_copy)
    with pytest.raises(BackupError, match="base actual no se sustituyó"):
        service.restore(selected.path, confirmed=True)
    assert _names(session_factory) == ["Original", "También original"]
    assert len(list((tmp_path / "Respaldos").glob("km0_seguridad_*.db"))) == 1


def test_restore_verification_failure_recovers_previous_database(session_factory, tmp_path, monkeypatch):
    engine = session_factory.kw["bind"]
    service = BackupService(engine, tmp_path / "Respaldos")
    _add_client(session_factory, "1", "Original")
    selected = service.create_backup()
    _add_client(session_factory, "2", "También original")
    validate = service._integrity_and_tables
    fail_once = True

    def fail_first_installed_database(path, expected_tables):
        nonlocal fail_once
        if path == service.database_path and fail_once:
            fail_once = False
            raise BackupError("simulated post-restore verification failure")
        return validate(path, expected_tables)

    monkeypatch.setattr(service, "_integrity_and_tables", fail_first_installed_database)
    with pytest.raises(BackupError, match="base anterior se recuperó"):
        service.restore(selected.path, confirmed=True)
    assert _names(session_factory) == ["Original", "También original"]
    assert len(list((tmp_path / "Respaldos").glob("km0_seguridad_*.db"))) == 1


def test_restore_refuses_active_session_then_succeeds_after_close(session_factory, tmp_path):
    engine = session_factory.kw["bind"]
    service = BackupService(engine, tmp_path / "Respaldos", maintenance_timeout=0.05)
    _add_client(session_factory, "1", "Se conserva")
    source = service.create_backup()
    _add_client(session_factory, "2", "También se conserva")
    active_session = session_factory()
    active_session.execute(select(Cliente.nom_cliente)).all()
    with pytest.raises(BackupError, match="operación usando la base"):
        service.restore(source.path, confirmed=True)
    assert _names(session_factory) == ["Se conserva", "También se conserva"]
    assert not list((tmp_path / "Respaldos").glob("km0_seguridad_*.db"))
    active_session.close()
    service.restore(source.path, confirmed=True)
    assert _names(session_factory) == ["Se conserva"]


def test_restore_refuses_an_open_session_without_a_checked_out_connection(session_factory, tmp_path):
    service = BackupService(session_factory.kw["bind"], tmp_path / "Respaldos", maintenance_timeout=0.02)
    _add_client(session_factory, "1", "Se conserva")
    source = service.create_backup()
    active_session = session_factory()
    with pytest.raises(BackupError, match="operación usando la base"):
        service.restore(source.path, confirmed=True)
    active_session.close()
    assert _names(session_factory) == ["Se conserva"]


def test_abandoned_session_is_unregistered_after_collection_and_restore_can_continue(session_factory, tmp_path):
    import weakref

    engine = session_factory.kw["bind"]
    service = BackupService(engine, tmp_path / "Respaldos", maintenance_timeout=0.1)
    _add_client(session_factory, "1", "Base guardada")
    source = service.create_backup()
    _add_client(session_factory, "2", "Fila reciente")
    abandoned = session_factory()
    coordinator = coordinator_for(engine)
    abandoned_ref = weakref.ref(abandoned)
    assert coordinator.active_sessions == 1
    del abandoned
    gc.collect()
    assert abandoned_ref() is None
    assert coordinator.active_sessions == 0
    service.restore(source.path, confirmed=True)
    assert _names(session_factory) == ["Base guardada"]


def test_new_sessions_are_blocked_during_maintenance_and_work_after_release(session_factory):
    engine = session_factory.kw["bind"]
    coordinator = coordinator_for(engine)
    with coordinator.maintenance(timeout=0.1):
        with pytest.raises(DatabaseMaintenanceError, match="restauración"):
            session_factory()
    with session_factory() as session:
        assert session.scalar(select(1)) == 1


def test_raw_engine_checkouts_are_blocked_during_maintenance(session_factory):
    engine = session_factory.kw["bind"]
    coordinator = coordinator_for(engine)
    with coordinator.maintenance(timeout=0.1):
        with pytest.raises(DatabaseMaintenanceError, match="restauración"):
            engine.connect()


def test_closed_old_session_cannot_reopen_during_maintenance(session_factory):
    engine = session_factory.kw["bind"]
    coordinator = coordinator_for(engine)
    old_session = session_factory()
    old_session.close()
    with coordinator.maintenance(timeout=0.1):
        with pytest.raises(DatabaseMaintenanceError, match="restauración"):
            old_session.execute(select(1))
    assert old_session.execute(select(1)).scalar_one() == 1
    old_session.close()


def test_active_raw_connection_aborts_restore_before_safety_or_replacement(session_factory, tmp_path):
    engine = session_factory.kw["bind"]
    service = BackupService(engine, tmp_path / "Respaldos", maintenance_timeout=0.02)
    _add_client(session_factory, "1", "Se conserva")
    source = service.create_backup()
    active_connection = engine.connect()
    try:
        with pytest.raises(BackupError, match="operación usando la base"):
            service.restore(source.path, confirmed=True)
        assert _names(session_factory) == ["Se conserva"]
        assert not list((tmp_path / "Respaldos").glob("km0_seguridad_*.db"))
    finally:
        active_connection.close()


def test_restore_rejects_paths_outside_backup_directory_and_temporary_files(session_factory, tmp_path):
    service = BackupService(session_factory.kw["bind"], tmp_path / "Respaldos")
    source = service.create_backup()
    outside = tmp_path / "external.db"
    shutil.copy2(source.path, outside)
    temporary = service.backup_dir / ".km0_manual_20261228_120000_000000.tmp.db"
    shutil.copy2(source.path, temporary)
    wrong_extension = service.backup_dir / "km0_manual_20261228_120000_000000.sqlite"
    shutil.copy2(source.path, wrong_extension)
    for rejected in (outside, temporary, wrong_extension):
        with pytest.raises(BackupError):
            service.restore(rejected, confirmed=True)


def test_restore_rejects_symlink_that_resolves_outside_backup_directory(session_factory, tmp_path):
    service = BackupService(session_factory.kw["bind"], tmp_path / "Respaldos")
    source = service.create_backup()
    outside = tmp_path / "outside.db"
    shutil.copy2(source.path, outside)
    alias = service.backup_dir / source.path.name
    alias.unlink()
    try:
        alias.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("El sistema no permite crear enlaces simbólicos en este entorno.")
    with pytest.raises(BackupError, match="carpeta de respaldos"):
        service.restore(alias, confirmed=True)


def test_schema_validation_rejects_expected_table_names_with_wrong_columns(session_factory, tmp_path):
    from sqlalchemy.schema import CreateTable
    from sqlalchemy.dialects.sqlite import dialect
    from taller_bicicletas.database.base import Base

    broken = tmp_path / "broken_columns.db"
    with sqlite3.connect(broken) as connection:
        for table in Base.metadata.sorted_tables:
            if table.name == "cliente":
                connection.execute("CREATE TABLE cliente (wrong_column TEXT PRIMARY KEY)")
            else:
                connection.execute(str(CreateTable(table).compile(dialect=dialect())))
    with pytest.raises(BackupError, match="estructura"):
        BackupService(session_factory.kw["bind"], tmp_path / "Respaldos").validate(broken)


def test_schema_validation_rejects_wrong_foreign_key_definition(session_factory, tmp_path):
    from sqlalchemy.schema import CreateTable
    from sqlalchemy.dialects.sqlite import dialect
    from taller_bicicletas.database.base import Base

    broken = tmp_path / "broken_fk.db"
    with sqlite3.connect(broken) as connection:
        for table in Base.metadata.sorted_tables:
            ddl = str(CreateTable(table).compile(dialect=dialect()))
            if table.name == "bicicleta":
                ddl = ddl.replace('REFERENCES cliente (ced_cliente)', 'REFERENCES tecnico (ced_tecnico)')
            connection.execute(ddl)
    with pytest.raises(BackupError, match="relaciones"):
        BackupService(session_factory.kw["bind"], tmp_path / "Respaldos").validate(broken)


def test_schema_validation_rejects_rows_violating_foreign_keys(session_factory, tmp_path):
    engine = session_factory.kw["bind"]
    service = BackupService(engine, tmp_path / "Respaldos")
    broken = tmp_path / "broken_rows.db"
    service._copy_database(service.database_path, broken)
    with sqlite3.connect(broken) as connection:
        connection.execute("PRAGMA foreign_keys=OFF")
        connection.execute("INSERT INTO bicicleta (ced_cliente, id_tipo, id_marca, col_bici) VALUES ('missing', 77, 88, NULL)")
    with pytest.raises(BackupError, match="relaciones incompletas"):
        service.validate(broken)


def _make_model_schema(path, table_transform=None):
    from sqlalchemy.dialects.sqlite import dialect
    from sqlalchemy.schema import CreateTable
    from taller_bicicletas.database.base import Base

    with sqlite3.connect(path) as connection:
        for table in Base.metadata.sorted_tables:
            ddl = str(CreateTable(table).compile(dialect=dialect()))
            if table_transform:
                ddl = table_transform(table.name, ddl)
            connection.execute(ddl)


def test_integer_primary_key_preserves_rowid_id_generation_and_rejects_int_primary_key(session_factory, tmp_path):
    good = tmp_path / "integer_pk.db"
    _make_model_schema(good)
    service = BackupService(session_factory.kw["bind"], tmp_path / "Respaldos")
    assert service.validate(good).valid
    with sqlite3.connect(good) as connection:
        connection.execute("INSERT INTO tipo_bicicleta (nom_tipo) VALUES ('Generado')")
        assert connection.execute("SELECT id_tipo FROM tipo_bicicleta").fetchone()[0] == 1

    wrong = tmp_path / "int_pk.db"

    def replace_integer_pk(table, ddl):
        if table == "tipo_bicicleta":
            return ddl.replace("id_tipo INTEGER NOT NULL", "id_tipo INT NOT NULL")
        return ddl

    _make_model_schema(wrong, replace_integer_pk)
    with pytest.raises(BackupError, match="generación de identificadores"):
        service.validate(wrong)
    with sqlite3.connect(wrong) as connection:
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute("INSERT INTO tipo_bicicleta (nom_tipo) VALUES ('Sin rowid')")


@pytest.mark.parametrize("extra_object", [
    "CREATE VIEW vista_ajena AS SELECT ced_cliente FROM cliente",
    "CREATE TRIGGER trigger_ajeno AFTER INSERT ON cliente BEGIN UPDATE cliente SET nom_cliente='alterado' WHERE ced_cliente=NEW.ced_cliente; END",
])
def test_schema_validation_rejects_unexpected_views_and_triggers(session_factory, tmp_path, extra_object):
    path = tmp_path / "extra_object.db"
    _make_model_schema(path)
    with closing(sqlite3.connect(path)) as connection:
        connection.execute(extra_object)
        connection.commit()
    service = BackupService(session_factory.kw["bind"], tmp_path / "Respaldos")
    with pytest.raises(BackupError, match="vistas o triggers"):
        service.validate(path)


def test_restore_rejects_mutating_trigger_before_installing_it(session_factory, tmp_path):
    engine = session_factory.kw["bind"]
    service = BackupService(engine, tmp_path / "Respaldos")
    _add_client(session_factory, "1", "Se conserva")
    source = service.create_backup()
    with closing(sqlite3.connect(source.path)) as connection:
        connection.execute(
            "CREATE TRIGGER mutar_cliente AFTER INSERT ON cliente "
            "BEGIN UPDATE cliente SET nom_cliente='alterado' WHERE ced_cliente=NEW.ced_cliente; END"
        )
        connection.commit()

    with pytest.raises(BackupError, match="vistas o triggers"):
        service.restore(source.path, confirmed=True)
    assert _raw_live_state(service.database_path) == ("ok", ["Se conserva"])
    with closing(sqlite3.connect(service.database_path)) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='trigger' AND name='mutar_cliente'"
        ).fetchone()[0] == 0
    assert not list(service.backup_dir.glob("km0_seguridad_*.db"))


def test_schema_validation_rejects_missing_expected_table(session_factory, tmp_path):
    path = tmp_path / "missing_table.db"
    _make_model_schema(path)
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("DROP TABLE tecnico")
        connection.commit()
    with pytest.raises(BackupError, match="tablas"):
        BackupService(session_factory.kw["bind"], tmp_path / "Respaldos").validate(path)


@pytest.mark.parametrize("replacement", [None, "precio_unitario >= 0 OR 1 = 1"])
def test_check_constraints_must_match_model_exactly(session_factory, tmp_path, replacement):
    correct = tmp_path / "check_correct.db"
    _make_model_schema(correct)
    service = BackupService(session_factory.kw["bind"], tmp_path / "Respaldos")
    assert service.validate(correct).valid
    broken = tmp_path / ("check_removed.db" if replacement is None else "check_weakened.db")

    def replace_check(table, ddl):
        if table != "repuesto":
            return ddl
        original = "CHECK (precio_unitario >= 0)"
        return ddl.replace(original, "" if replacement is None else f"CHECK ({replacement})")

    _make_model_schema(broken, replace_check)
    with pytest.raises(BackupError, match="restricciones|definición"):
        service.validate(broken)


@pytest.mark.parametrize("index_sql", [
    "CREATE UNIQUE INDEX uq_email_test ON cliente (email_cliente) WHERE email_cliente IS NOT NULL",
    "CREATE INDEX uq_email_test ON cliente (email_cliente)",
    "CREATE UNIQUE INDEX uq_duplicate_email_test ON cliente (email_cliente)",
])
def test_unique_index_must_be_complete_and_unique(session_factory, tmp_path, index_sql):
    broken = tmp_path / "index.db"
    from sqlalchemy.dialects.sqlite import dialect
    from sqlalchemy.schema import CreateTable
    from taller_bicicletas.database.base import Base

    correct = tmp_path / "unique_index_correct.db"
    _make_model_schema(correct)
    service = BackupService(session_factory.kw["bind"], tmp_path / "Respaldos")
    assert service.validate(correct).valid

    with sqlite3.connect(broken) as connection:
        for table in Base.metadata.sorted_tables:
            ddl = str(CreateTable(table).compile(dialect=dialect()))
            if table.name == "cliente":
                ddl = ddl.replace(", CONSTRAINT uq_cliente_email_cliente UNIQUE (email_cliente)", "")
            connection.execute(ddl)
        connection.execute(index_sql)
    with pytest.raises(BackupError, match="índices|valores únicos"):
        BackupService(session_factory.kw["bind"], tmp_path / "Respaldos").validate(broken)


def test_restore_from_delete_journal_and_reconnects_factory(session_factory, tmp_path):
    engine = session_factory.kw["bind"]
    service = BackupService(engine, tmp_path / "Respaldos")
    _add_client(session_factory, "1", "Restaurado")
    source = service.create_backup()
    with closing(sqlite3.connect(service.database_path)) as connection:
        assert connection.execute("PRAGMA journal_mode").fetchone()[0].lower() == "delete"
    _add_client(session_factory, "2", "Se elimina")
    service.restore(source.path, confirmed=True)
    assert _names(session_factory) == ["Restaurado"]
    with closing(sqlite3.connect(service.database_path)) as connection:
        assert connection.execute("PRAGMA journal_mode").fetchone()[0].lower() == "delete"
    assert not Path(str(service.database_path) + "-wal").exists()
    assert not Path(str(service.database_path) + "-shm").exists()


def test_restore_from_wal_checkpoints_and_returns_to_delete(session_factory, tmp_path):
    engine = session_factory.kw["bind"]
    service = BackupService(engine, tmp_path / "Respaldos")
    with closing(sqlite3.connect(service.database_path)) as connection:
        assert connection.execute("PRAGMA journal_mode=WAL").fetchone()[0].lower() == "wal"
    _add_client(session_factory, "1", "En la copia")
    source = service.create_backup()
    _add_client(session_factory, "2", "Después")
    service.restore(source.path, confirmed=True)
    assert _names(session_factory) == ["En la copia"]
    with closing(sqlite3.connect(service.database_path)) as connection:
        assert connection.execute("PRAGMA journal_mode").fetchone()[0].lower() == "delete"
    assert not Path(str(service.database_path) + "-wal").exists()
    assert not Path(str(service.database_path) + "-shm").exists()


def test_incomplete_wal_checkpoint_aborts_before_replacing_database(session_factory, tmp_path):
    engine = session_factory.kw["bind"]
    service = BackupService(engine, tmp_path / "Respaldos", maintenance_timeout=0.05)
    with sqlite3.connect(service.database_path) as connection:
        connection.execute("PRAGMA journal_mode=WAL")
    _add_client(session_factory, "1", "Base original")
    source = service.create_backup()
    reader = sqlite3.connect(service.database_path, isolation_level=None)
    reader.execute("BEGIN")
    reader.execute("SELECT * FROM cliente").fetchall()
    writer = sqlite3.connect(service.database_path)
    writer.execute("INSERT INTO cliente (ced_cliente, nom_cliente, email_cliente) VALUES ('2', 'WAL pendiente', '2@example.invalid')")
    writer.commit()
    try:
        with pytest.raises(BackupError, match="checkpoint WAL"):
            service.restore(source.path, confirmed=True)
        assert _names(session_factory) == ["Base original", "WAL pendiente"]
        assert len(list((tmp_path / "Respaldos").glob("km0_seguridad_*.db"))) == 1
    finally:
        reader.rollback()
        reader.close()
        writer.close()


def test_wal_mode_change_failure_aborts_without_replacing_database(session_factory, tmp_path):
    engine = session_factory.kw["bind"]
    service = BackupService(engine, tmp_path / "Respaldos")
    with sqlite3.connect(service.database_path) as connection:
        connection.execute("PRAGMA journal_mode=WAL")
    _add_client(session_factory, "1", "Base original")
    source = service.create_backup()
    with closing(sqlite3.connect(service.database_path)) as connection:
        connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    reader = sqlite3.connect(service.database_path, isolation_level=None)
    reader.execute("BEGIN")
    reader.execute("SELECT * FROM cliente").fetchall()
    try:
        with pytest.raises(BackupError, match="modo DELETE"):
            service.restore(source.path, confirmed=True)
        assert _names(session_factory) == ["Base original"]
    finally:
        reader.rollback()
        reader.close()


def test_real_replace_failure_preserves_current_database_and_safety_copy(session_factory, tmp_path, monkeypatch):
    import taller_bicicletas.backups.backup_service as backup_module

    engine = session_factory.kw["bind"]
    service = BackupService(engine, tmp_path / "Respaldos")
    _add_client(session_factory, "1", "Actual")
    source = service.create_backup()
    _add_client(session_factory, "2", "No se reemplaza")
    real_replace = backup_module.os.replace

    def fail_stage_replace(src, dst):
        if Path(dst) == service.database_path and Path(src).name.startswith(".km0_restore_"):
            raise OSError("simulated os.replace failure")
        return real_replace(src, dst)

    monkeypatch.setattr(backup_module.os, "replace", fail_stage_replace)
    with pytest.raises(BackupError, match="base actual; se conservó"):
        service.restore(source.path, confirmed=True)
    assert _names(session_factory) == ["Actual", "No se reemplaza"]
    assert _raw_live_state(service.database_path) == ("ok", ["Actual", "No se reemplaza"])
    safety_paths = list((tmp_path / "Respaldos").glob("km0_seguridad_*.db"))
    assert len(safety_paths) == 1
    assert service.validate(safety_paths[0]).valid


def test_failed_recovery_keeps_safety_copy_and_reports_manual_recovery(session_factory, tmp_path, monkeypatch):
    import taller_bicicletas.backups.backup_service as backup_module

    engine = session_factory.kw["bind"]
    service = BackupService(engine, tmp_path / "Respaldos")
    _add_client(session_factory, "1", "Anterior")
    source = service.create_backup()
    _add_client(session_factory, "2", "Actual")
    original_verify = service._verify_live_database
    fail_verify = True

    def fail_first_verify():
        nonlocal fail_verify
        if fail_verify:
            fail_verify = False
            raise BackupError("simulated verification failure")
        return original_verify()

    real_replace = backup_module.os.replace

    def fail_recovery_replace(src, dst):
        if Path(dst) == service.database_path and Path(src).name.startswith(".km0_recovery_"):
            raise OSError("simulated recovery replace failure")
        return real_replace(src, dst)

    monkeypatch.setattr(service, "_verify_live_database", fail_first_verify)
    monkeypatch.setattr(backup_module.os, "replace", fail_recovery_replace)
    with pytest.raises(BackupError, match="recuperación manual") as error:
        service.restore(source.path, confirmed=True)
    safety_paths = list((tmp_path / "Respaldos").glob("km0_seguridad_*.db"))
    assert len(safety_paths) == 1
    assert str(safety_paths[0]) in str(error.value)
    assert service.validate(safety_paths[0]).valid
    # First replacement succeeded; failed safety installation leaves that new
    # database active. The untouched safety file is the recoverable old state.
    assert _raw_live_state(service.database_path) == ("ok", ["Anterior"])
    assert _raw_live_state(safety_paths[0])[1] == ["Actual", "Anterior"]


def test_failed_recovery_verification_checks_active_database_and_preserves_safety(session_factory, tmp_path, monkeypatch):
    engine = session_factory.kw["bind"]
    service = BackupService(engine, tmp_path / "Respaldos")
    _add_client(session_factory, "1", "Anterior")
    source = service.create_backup()
    _add_client(session_factory, "2", "Actual")
    original_verify = service._verify_live_database
    calls = 0

    def fail_restore_and_recovery_verification():
        nonlocal calls
        calls += 1
        if calls <= 2:
            raise BackupError("simulated verification failure")
        return original_verify()

    monkeypatch.setattr(service, "_verify_live_database", fail_restore_and_recovery_verification)
    with pytest.raises(BackupError, match="recuperación manual"):
        service.restore(source.path, confirmed=True)
    safety_paths = list((tmp_path / "Respaldos").glob("km0_seguridad_*.db"))
    assert len(safety_paths) == 1
    assert service.validate(safety_paths[0]).valid
    # The safety replacement did happen and is structurally sound, but the
    # injected verification failure means the service correctly requests manual review.
    assert _raw_live_state(service.database_path) == ("ok", ["Actual", "Anterior"])
    assert _raw_live_state(safety_paths[0])[1] == ["Actual", "Anterior"]


def test_real_corruption_during_recovery_verification_keeps_safety_and_reports_manual_recovery(
    session_factory, tmp_path, monkeypatch,
):
    engine = session_factory.kw["bind"]
    service = BackupService(engine, tmp_path / "Respaldos")
    _add_client(session_factory, "1", "Anterior")
    selected = service.create_backup()
    _add_client(session_factory, "2", "Actual")
    original_verify = service._verify_live_database
    calls = 0

    def fail_restore_then_corrupt_recovered_file():
        nonlocal calls
        calls += 1
        if calls == 1:
            raise BackupError("simulated installed-database verification failure")
        if calls == 2:
            service.database_path.write_bytes(b"not a SQLite database")
        return original_verify()

    monkeypatch.setattr(service, "_verify_live_database", fail_restore_then_corrupt_recovered_file)
    with pytest.raises(BackupError, match="recuperaci\u00f3n manual"):
        service.restore(selected.path, confirmed=True)

    assert service.database_path.is_file()
    with pytest.raises(sqlite3.DatabaseError):
        with closing(sqlite3.connect(service.database_path)) as connection:
            connection.execute("PRAGMA integrity_check").fetchone()
    safety = list(service.backup_dir.glob("km0_seguridad_*.db"))
    assert len(safety) == 1
    assert service.validate(safety[0]).valid
    assert _raw_live_state(safety[0])[1] == ["Actual", "Anterior"]


def test_final_validate_failure_recovers_previous_database(session_factory, tmp_path, monkeypatch):
    engine = session_factory.kw["bind"]
    service = BackupService(engine, tmp_path / "Respaldos")
    _add_client(session_factory, "1", "Anterior")
    selected = service.create_backup()
    _add_client(session_factory, "2", "Actual")
    original_validate = service.validate
    failed = False

    def fail_final_active_validation(path):
        nonlocal failed
        if Path(path).resolve() == service.database_path and not failed:
            failed = True
            raise BackupError("simulated final validation failure")
        return original_validate(path)

    monkeypatch.setattr(service, "validate", fail_final_active_validation)
    with pytest.raises(BackupError, match="base anterior se recuperó"):
        service.restore(selected.path, confirmed=True)
    assert _raw_live_state(service.database_path) == ("ok", ["Actual", "Anterior"])
    safety = list(service.backup_dir.glob("km0_seguridad_*.db"))
    assert len(safety) == 1
    assert service.validate(safety[0]).valid


def test_stage_cleanup_failure_does_not_mask_primary_restore_error(session_factory, tmp_path, monkeypatch):
    engine = session_factory.kw["bind"]
    service = BackupService(engine, tmp_path / "Respaldos")
    _add_client(session_factory, "1", "Restaurado")
    selected = service.create_backup()
    _add_client(session_factory, "2", "Actual")

    def fail_prepare():
        raise BackupError("simulated preparation failure")

    monkeypatch.setattr(service, "_prepare_live_database", fail_prepare)
    original_unlink = Path.unlink
    failed_paths = []

    def fail_restore_stage_cleanup(path, *args, **kwargs):
        if path.name.startswith(".km0_restore_"):
            failed_paths.append(path)
            raise PermissionError("simulated temporary cleanup failure")
        return original_unlink(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", fail_restore_stage_cleanup)
    with pytest.raises(BackupError, match="simulated preparation failure"):
        service.restore(selected.path, confirmed=True)
    assert _raw_live_state(service.database_path) == ("ok", ["Actual", "Restaurado"])
    assert failed_paths and failed_paths[0].exists()
    safety = list(service.backup_dir.glob("km0_seguridad_*.db"))
    assert len(safety) == 1
    assert service.validate(safety[0]).valid


def test_recovery_cleanup_failure_does_not_hide_recovery_result(session_factory, tmp_path, monkeypatch):
    engine = session_factory.kw["bind"]
    service = BackupService(engine, tmp_path / "Respaldos")
    _add_client(session_factory, "1", "Anterior")
    selected = service.create_backup()
    _add_client(session_factory, "2", "Actual")
    original_verify = service._verify_live_database
    fail_first = True

    def fail_install_verify_once():
        nonlocal fail_first
        if fail_first:
            fail_first = False
            raise BackupError("simulated installed-database verification failure")
        return original_verify()

    original_unlink = Path.unlink

    def fail_recovery_temp_cleanup(path, *args, **kwargs):
        if path.name.startswith(".km0_recovery_"):
            raise PermissionError("simulated recovery temporary cleanup failure")
        return original_unlink(path, *args, **kwargs)

    monkeypatch.setattr(service, "_verify_live_database", fail_install_verify_once)
    monkeypatch.setattr(Path, "unlink", fail_recovery_temp_cleanup)
    with pytest.raises(BackupError, match="base anterior se recuperó") as error:
        service.restore(selected.path, confirmed=True)
    assert "temporary cleanup" not in str(error.value)
    assert _raw_live_state(service.database_path) == ("ok", ["Actual", "Anterior"])
    safety = list(service.backup_dir.glob("km0_seguridad_*.db"))
    assert len(safety) == 1
    assert service.validate(safety[0]).valid
    assert service.validate(safety[0]).valid


def test_maintenance_is_released_after_restore_exception(session_factory, tmp_path, monkeypatch):
    engine = session_factory.kw["bind"]
    service = BackupService(engine, tmp_path / "Respaldos")
    _add_client(session_factory, "1", "Actual")
    source = service.create_backup()
    original_prepare = service._prepare_live_database

    def fail_prepare():
        raise BackupError("simulated journal failure")

    monkeypatch.setattr(service, "_prepare_live_database", fail_prepare)
    with pytest.raises(BackupError, match="journal failure"):
        service.restore(source.path, confirmed=True)
    monkeypatch.setattr(service, "_prepare_live_database", original_prepare)
    with session_factory() as session:
        assert session.scalar(select(1)) == 1


def test_single_instance_guard_rejects_second_process_and_releases(tmp_path):
    lock_path = tmp_path / "km0.lock"
    script = (
        "import sys,time; from pathlib import Path; "
        "from taller_bicicletas.core.single_instance import SingleInstanceGuard; "
        "g=SingleInstanceGuard(Path(sys.argv[1])); print(g.acquire(), flush=True); time.sleep(0.2); g.release()"
    )
    process = subprocess.Popen([sys.executable, "-c", script, str(lock_path)], stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True)
    try:
        assert process.stdout.readline().strip() == "True"
        second = SingleInstanceGuard(lock_path)
        assert not second.acquire()
        process.wait(timeout=5)
        assert second.acquire()
        second.release()
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=5)


def test_database_lock_path_is_shared_for_same_sqlite_file(tmp_path):
    database = tmp_path / "shared" / "taller.sqlite3"
    first = lock_path_for_database(f"sqlite:///{database.as_posix()}", tmp_path / "one.db", tmp_path / "one")
    second = lock_path_for_database(f"sqlite:///{database.as_posix()}", tmp_path / "two.db", tmp_path / "two")
    assert first == second


def test_create_backup_reports_unwritable_destination(session_factory, tmp_path):
    not_a_directory = tmp_path / "not-dir"
    not_a_directory.write_text("file")
    service = BackupService(session_factory.kw["bind"], not_a_directory)
    with pytest.raises((BackupError, OSError)):
        service.create_backup()
