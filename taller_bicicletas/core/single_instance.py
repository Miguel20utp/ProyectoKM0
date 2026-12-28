"""Bloqueo de proceso único con liberación automática al terminar el proceso."""

import os
import hashlib
import errno
from pathlib import Path
from sqlalchemy.engine import make_url


class InstanceAlreadyRunning(RuntimeError):
    """El bloqueo pertenece a otra instancia de KM0."""


class InstanceLockError(RuntimeError):
    """No se pudo verificar o adquirir el archivo de bloqueo."""


class SingleInstanceGuard:
    def __init__(self, lock_path: Path):
        self.lock_path = Path(lock_path)
        self._file = None
        self._locked = False

    def acquire(self) -> bool:
        if self._locked:
            return True
        try:
            self.lock_path.parent.mkdir(parents=True, exist_ok=True)
            handle = self.lock_path.open("a+b")
        except PermissionError as exc:
            raise InstanceLockError(f"No hay permisos para crear o abrir el archivo de bloqueo: {self.lock_path}") from exc
        except OSError as exc:
            raise InstanceLockError(f"No se pudo abrir el archivo de bloqueo {self.lock_path}: {exc}") from exc
        try:
            handle.seek(0, os.SEEK_END)
            if handle.tell() == 0:
                handle.write(b"\0")
                handle.flush()
            handle.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            handle.close()
            if os.name == "nt":
                # msvcrt reports a contended byte range as ERROR_LOCK_VIOLATION.
                # An ambiguous access-denied result fails closed.
                if getattr(exc, "winerror", None) == 33 or exc.errno == errno.EACCES:
                    return False
            elif exc.errno in (errno.EACCES, errno.EAGAIN):
                return False
            raise InstanceLockError(f"No se pudo adquirir el archivo de bloqueo {self.lock_path}: {exc}") from exc
        self._file = handle
        self._locked = True
        return True

    def release(self) -> None:
        if not self._locked or self._file is None:
            return
        try:
            self._file.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self._file.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self._file.fileno(), fcntl.LOCK_UN)
        finally:
            self._file.close()
            self._file = None
            self._locked = False

    def __enter__(self):
        if not self.acquire():
            raise InstanceAlreadyRunning("KM0 ya está abierto.")
        return self

    def __exit__(self, _exc_type, _exc, _traceback):
        self.release()


def lock_path_for_database(database_url: str | None, default_database: Path, fallback_directory: Path) -> Path:
    """Usa un lock junto al archivo SQLite para coordinar incluso Documentos distintos."""
    if not database_url:
        database_path = Path(default_database).expanduser().resolve()
        return database_path.with_name(database_path.name + ".km0.lock")
    try:
        url = make_url(database_url)
    except Exception:
        digest = hashlib.sha256(database_url.encode("utf-8")).hexdigest()[:20]
        return Path(fallback_directory) / f".km0-instance-{digest}.lock"
    if url.get_backend_name() == "sqlite" and url.database not in (None, ":memory:"):
        database_path = Path(url.database).expanduser().resolve()
        return database_path.with_name(database_path.name + ".km0.lock")
    digest = hashlib.sha256(str(url).encode("utf-8")).hexdigest()[:20]
    return Path(fallback_directory) / f".km0-instance-{digest}.lock"
