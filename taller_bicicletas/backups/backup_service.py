"""Creación, validación y restauración segura de bases SQLite de KM0."""

from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
import os
from pathlib import Path
import re
import sqlite3
import tempfile
from urllib.parse import quote

from sqlalchemy.dialects.sqlite import dialect as sqlite_dialect
from sqlalchemy.engine import Engine
from sqlalchemy.schema import CreateTable, UniqueConstraint

from taller_bicicletas.database.base import Base
from taller_bicicletas.database.coordination import DatabaseMaintenanceError, coordinator_for
from taller_bicicletas.models import import_models


class BackupError(Exception):
    """Error comprensible al trabajar con una copia de seguridad."""


@dataclass(frozen=True)
class BackupInfo:
    path: Path
    created_at: datetime
    size: int
    valid: bool


class BackupService:
    # SQLAlchemy models currently declare no SQLite views or triggers.
    # Keep the allow-list explicit because either object can change runtime behavior.
    expected_views: frozenset[str] = frozenset()
    expected_triggers: frozenset[str] = frozenset()

    def __init__(self, engine: Engine, backup_dir: Path, maintenance_timeout: float = 5.0):
        if engine.dialect.name != "sqlite" or not engine.url.database or engine.url.database == ":memory:":
            raise BackupError("Los respaldos requieren una base SQLite guardada en un archivo.")
        self.engine = engine
        self.database_path = Path(engine.url.database).expanduser().resolve()
        self.backup_dir = Path(backup_dir)
        self.maintenance_timeout = maintenance_timeout
        self.coordinator = coordinator_for(engine)
        import_models()
        self.expected_tables = set(Base.metadata.tables)

    @staticmethod
    def _quote_identifier(identifier: str) -> str:
        return '"' + identifier.replace('"', '""') + '"'

    @staticmethod
    def _type_affinity(declared_type: str) -> str:
        value = (declared_type or "").upper()
        if "INT" in value:
            return "INTEGER"
        if any(token in value for token in ("CHAR", "CLOB", "TEXT")):
            return "TEXT"
        if not value or "BLOB" in value:
            return "BLOB"
        if any(token in value for token in ("REAL", "FLOA", "DOUB")):
            return "REAL"
        return "NUMERIC"

    @staticmethod
    def _normalized_sql(value: str) -> str:
        return re.sub(r"\s+", "", value).replace('"', "").replace("`", "").lower()

    @classmethod
    def _validate_schema(cls, connection: sqlite3.Connection, expected_tables: set[str]) -> None:
        tables = {table.name: table for table in Base.metadata.sorted_tables}
        actual_tables = {
            row[0]: row[1]
            for row in connection.execute("SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
        }
        missing = expected_tables - set(actual_tables)
        extra = set(actual_tables) - expected_tables
        if missing or extra:
            raise BackupError("El archivo no contiene exactamente las tablas de KM0.")

        for object_type, expected_names in (
            ("view", cls.expected_views),
            ("trigger", cls.expected_triggers),
        ):
            actual_names = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master "
                    "WHERE type = ? AND name NOT LIKE 'sqlite_%'",
                    (object_type,),
                )
            }
            if actual_names != set(expected_names):
                raise BackupError("El archivo contiene vistas o triggers no declarados por KM0.")

        dialect = sqlite_dialect()
        for table_name, model_table in tables.items():
            pragma_table = cls._quote_identifier(table_name)
            rows = connection.execute(f"PRAGMA table_info({pragma_table})").fetchall()
            actual_columns = {row[1]: row for row in rows}
            expected_names = {column.name for column in model_table.columns}
            if set(actual_columns) != expected_names:
                raise BackupError(f"La estructura de la tabla {table_name} no es compatible con KM0.")

            expected_pk = [column.name for column in model_table.primary_key.columns]
            actual_pk = [row[1] for row in sorted(rows, key=lambda item: item[5]) if row[5]]
            if actual_pk != expected_pk:
                raise BackupError(f"La clave principal de la tabla {table_name} no es compatible con KM0.")

            for column in model_table.columns:
                row = actual_columns[column.name]
                expected_type = column.type.compile(dialect=dialect)
                if cls._type_affinity(row[2]) != cls._type_affinity(expected_type):
                    raise BackupError(f"El tipo de la columna {table_name}.{column.name} no es compatible con KM0.")
                if column.primary_key and column.autoincrement is True:
                    if row[2].strip().upper() != "INTEGER" or row[5] != 1:
                        raise BackupError(
                            f"La columna {table_name}.{column.name} no conserva la generación de identificadores de KM0."
                        )
                actual_nullable = not bool(row[3]) and not bool(row[5])
                if bool(column.nullable) != actual_nullable:
                    raise BackupError(f"La nulabilidad de {table_name}.{column.name} no es compatible con KM0.")

            expected_indexes: set[tuple[tuple[str, ...], bool, bool]] = set()
            for column in model_table.columns:
                if column.unique:
                    expected_indexes.add(((column.name,), True, False))
                if column.index:
                    expected_indexes.add(((column.name,), False, False))
            for constraint in model_table.constraints:
                if isinstance(constraint, UniqueConstraint):
                    expected_indexes.add((tuple(column.name for column in constraint.columns), True, False))
            for index in model_table.indexes:
                expected_indexes.add((tuple(expression.name for expression in index.expressions), bool(index.unique), False))

            actual_indexes: list[tuple[tuple[str, ...], bool, bool]] = []
            for index_row in connection.execute(f"PRAGMA index_list({pragma_table})"):
                _seq, index_name, is_unique, origin, partial = index_row
                if origin == "pk":
                    continue
                index_pragma = cls._quote_identifier(index_name)
                columns = tuple(row[2] for row in connection.execute(f"PRAGMA index_info({index_pragma})"))
                if any(column is None for column in columns):
                    raise BackupError(f"Hay un índice no compatible en la tabla {table_name}.")
                actual_indexes.append((columns, bool(is_unique), bool(partial)))
            # Preserve multiplicity: an extra explicit index can duplicate the
            # shape of a model's sqlite_autoindex and must still be rejected.
            if sorted(actual_indexes) != sorted(expected_indexes):
                raise BackupError(f"Los índices o valores únicos de la tabla {table_name} no son compatibles con KM0.")

            expected_foreign_keys = set()
            for constraint in model_table.foreign_key_constraints:
                local_columns = tuple(element.parent.name for element in constraint.elements)
                remote_table = next(iter(constraint.elements)).column.table.name
                remote_columns = tuple(element.column.name for element in constraint.elements)
                expected_foreign_keys.add((local_columns, remote_table, remote_columns,
                                           (constraint.onupdate or "NO ACTION").upper(),
                                           (constraint.ondelete or "NO ACTION").upper()))
            grouped_foreign_keys: dict[int, list[tuple]] = {}
            for row in connection.execute(f"PRAGMA foreign_key_list({pragma_table})"):
                grouped_foreign_keys.setdefault(row[0], []).append(row)
            actual_foreign_keys = set()
            for entries in grouped_foreign_keys.values():
                entries.sort(key=lambda row: row[1])
                actual_foreign_keys.add((tuple(row[3] for row in entries), entries[0][2],
                                         tuple(row[4] for row in entries), entries[0][5].upper(),
                                         entries[0][6].upper()))
            if actual_foreign_keys != expected_foreign_keys:
                raise BackupError(f"Las relaciones de la tabla {table_name} no son compatibles con KM0.")

            # SQLite no expone CHECK mediante PRAGMA. La comparación completa del
            # DDL es deliberadamente conservadora: evita aceptar CHECK debilitados,
            # restricciones extra y formas de PK con semántica distinta.
            expected_sql = str(CreateTable(model_table).compile(dialect=dialect))
            if cls._normalized_sql(actual_tables[table_name] or "") != cls._normalized_sql(expected_sql):
                raise BackupError(f"Las restricciones o la definición de la tabla {table_name} no son compatibles con KM0.")

        if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise BackupError("El respaldo contiene registros con relaciones incompletas.")

    @classmethod
    def _integrity_and_tables(cls, path: Path, expected_tables: set[str]) -> None:
        if not path.is_file() or path.stat().st_size == 0:
            raise BackupError("El archivo no existe o está vacío.")
        encoded_path = quote(path.resolve().as_posix(), safe="/:")
        try:
            with closing(sqlite3.connect(f"file:{encoded_path}?mode=ro", uri=True, timeout=5)) as connection:
                result = connection.execute("PRAGMA integrity_check").fetchone()
                if not result or result[0] != "ok":
                    raise BackupError("La base de datos está dañada y no se puede usar.")
                cls._validate_schema(connection, expected_tables)
        except sqlite3.DatabaseError as exc:
            raise BackupError("El archivo no es una base SQLite válida o está dañado.") from exc
        except OSError as exc:
            raise BackupError("No se pudo leer el archivo de respaldo.") from exc

    def validate(self, path: Path) -> BackupInfo:
        path = Path(path)
        self._integrity_and_tables(path, self.expected_tables)
        stat = path.stat()
        return BackupInfo(path.resolve(), datetime.fromtimestamp(stat.st_mtime), stat.st_size, True)

    def _authorized_backup(self, path: Path) -> Path:
        try:
            root = self.backup_dir.resolve(strict=True)
            candidate = Path(path).expanduser().resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise BackupError("No se encontró el respaldo seleccionado dentro de la carpeta de KM0.") from exc
        try:
            candidate.relative_to(root)
        except ValueError as exc:
            raise BackupError("Solo puedes restaurar archivos guardados en la carpeta de respaldos de KM0.") from exc
        if not candidate.is_file() or candidate.suffix.lower() != ".db":
            raise BackupError("Selecciona un archivo de respaldo .db válido.")
        if not re.fullmatch(r"km0_(?:manual|seguridad)_\d{8}_\d{6}_\d{6}\.db", candidate.name, re.IGNORECASE):
            raise BackupError("Los archivos temporales o ajenos a KM0 no se pueden restaurar.")
        return candidate

    def _copy_database(self, source: Path, destination: Path) -> None:
        with closing(sqlite3.connect(source, timeout=10)) as src:
            with closing(sqlite3.connect(destination, timeout=10)) as dst:
                src.backup(dst)
                mode = dst.execute("PRAGMA journal_mode=DELETE").fetchone()
                if not mode or mode[0].lower() != "delete":
                    raise BackupError("No se pudo preparar una copia SQLite en modo seguro.")

    def create_backup(self, label: str = "manual") -> BackupInfo:
        temp = None
        final = None
        published = False
        try:
            self.backup_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            final = self.backup_dir / f"km0_{label}_{stamp}.db"
            fd, temp_name = tempfile.mkstemp(prefix=".km0_backup_", suffix=".tmp", dir=self.backup_dir)
            os.close(fd)
            temp = Path(temp_name)
            self._copy_database(self.database_path, temp)
            self._integrity_and_tables(temp, self.expected_tables)
            with final.open("xb") as target, temp.open("rb") as source:
                published = True
                while chunk := source.read(1024 * 1024):
                    target.write(chunk)
                target.flush()
                os.fsync(target.fileno())
            return self.validate(final)
        except (OSError, sqlite3.Error, BackupError) as exc:
            if published and final is not None:
                try:
                    final.unlink(missing_ok=True)
                except OSError:
                    pass
            if isinstance(exc, BackupError):
                raise
            raise BackupError("No se pudo crear el respaldo. Revisa el espacio disponible y los permisos de la carpeta.") from exc
        finally:
            if temp is not None:
                try:
                    temp.unlink(missing_ok=True)
                except OSError:
                    pass
    def list_backups(self) -> list[BackupInfo]:
        if not self.backup_dir.exists():
            return []
        backups = []
        for path in self.backup_dir.glob("*.db"):
            try:
                allowed = self._authorized_backup(path)
                backups.append(self.validate(allowed))
            except (BackupError, OSError):
                continue
        return sorted(backups, key=lambda item: item.created_at, reverse=True)

    def _prepare_live_database(self) -> None:
        with closing(sqlite3.connect(self.database_path, timeout=0.25)) as connection:
            mode_row = connection.execute("PRAGMA journal_mode").fetchone()
            mode = mode_row[0].lower() if mode_row else ""
            if mode == "wal":
                try:
                    checkpoint = connection.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
                except sqlite3.Error as exc:
                    raise BackupError("SQLite no pudo completar el checkpoint WAL. La base actual no se reemplazó.") from exc
                if (not checkpoint or checkpoint[0] != 0 or checkpoint[1] < 0
                        or checkpoint[2] < 0 or checkpoint[1] != checkpoint[2]):
                    raise BackupError("SQLite no pudo completar el checkpoint WAL. La base actual no se reemplazó.")
            try:
                changed = connection.execute("PRAGMA journal_mode=DELETE").fetchone()
            except sqlite3.Error as exc:
                raise BackupError("SQLite no pudo cambiar de forma segura a modo DELETE. La base actual no se reemplazó.") from exc
            if not changed or changed[0].lower() != "delete":
                raise BackupError("SQLite no pudo cambiar de forma segura a modo DELETE. La base actual no se reemplazó.")
        for suffix in ("-wal", "-shm"):
            sidecar = Path(str(self.database_path) + suffix)
            if sidecar.exists():
                raise BackupError("SQLite todavía conserva archivos WAL activos. Cierra las operaciones abiertas e intenta de nuevo.")

    def _verify_live_database(self) -> None:
        self._integrity_and_tables(self.database_path, self.expected_tables)
        with closing(sqlite3.connect(self.database_path, timeout=5)) as connection:
            mode = connection.execute("PRAGMA journal_mode").fetchone()
            if not mode or mode[0].lower() != "delete":
                raise BackupError("La base restaurada no quedó en modo DELETE.")
        if any(Path(str(self.database_path) + suffix).exists() for suffix in ("-wal", "-shm")):
            raise BackupError("La base restaurada conserva archivos WAL inesperados.")
        with self.coordinator.allow_internal_checkout():
            with self.engine.connect() as connection:
                if connection.exec_driver_sql("SELECT 1").scalar_one() != 1:
                    raise BackupError("SQLAlchemy no pudo abrir la base restaurada.")

    def _recover_safety_copy(self, safety_path: Path) -> None:
        fd, recovery_name = tempfile.mkstemp(prefix=".km0_recovery_", suffix=".tmp", dir=self.database_path.parent)
        os.close(fd)
        recovery = Path(recovery_name)
        try:
            self._copy_database(safety_path, recovery)
            self._integrity_and_tables(recovery, self.expected_tables)
            os.replace(recovery, self.database_path)
            self._verify_live_database()
        finally:
            try:
                recovery.unlink(missing_ok=True)
            except OSError:
                # Cleanup must never hide the restore or recovery result. The
                # leftover file has a temporary name and is not restorable.
                pass

    def restore(self, path: Path, confirmed: bool = False) -> BackupInfo:
        if not confirmed:
            raise BackupError("La restauración requiere confirmación explícita.")
        source = self._authorized_backup(Path(path))
        self.validate(source)
        stage = None
        safety = None
        replaced = False
        try:
            with self.coordinator.maintenance(self.maintenance_timeout):
                # La barrera confirma que no hay Sessions ni conexiones prestadas.
                # dispose ahora cierra el pool ocioso antes de tocar el archivo.
                self.engine.dispose()
                safety = self.create_backup("seguridad")
                fd, stage_name = tempfile.mkstemp(prefix=".km0_restore_", suffix=".tmp", dir=self.database_path.parent)
                os.close(fd)
                stage = Path(stage_name)
                self._copy_database(source, stage)
                self._integrity_and_tables(stage, self.expected_tables)
                self._prepare_live_database()
                try:
                    os.replace(stage, self.database_path)
                    replaced = True
                    stage = None
                    self._verify_live_database()
                    # This second validation is part of installation too. Keep it
                    # inside the recovery boundary in case it fails independently.
                    restored = self.validate(self.database_path)
                except Exception as restore_error:
                    if replaced:
                        try:
                            self.engine.dispose()
                            self._recover_safety_copy(safety.path)
                        except Exception as recovery_error:
                            raise BackupError(
                                "Falló la restauración y no se pudo recuperar automáticamente la base anterior. "
                                f"Conserva el respaldo de seguridad para recuperación manual: {safety.path}"
                            ) from recovery_error
                        raise BackupError(
                            f"La restauración no terminó. La base anterior se recuperó desde {safety.path}."
                        ) from restore_error
                    raise BackupError(
                        f"No se pudo sustituir la base actual; se conservó. El respaldo de seguridad está en {safety.path}."
                    ) from restore_error
                return restored
        except DatabaseMaintenanceError as exc:
            raise BackupError(str(exc)) from exc
        except BackupError:
            raise
        except (OSError, sqlite3.Error) as exc:
            safety_text = f" El respaldo de seguridad está en {safety.path}." if safety else ""
            raise BackupError(f"No se pudo completar la restauración; la base actual no se sustituyó.{safety_text}") from exc
        finally:
            if stage is not None:
                try:
                    stage.unlink(missing_ok=True)
                except OSError:
                    pass

