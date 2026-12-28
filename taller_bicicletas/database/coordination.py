"""Barrera de mantenimiento para conexiones SQLAlchemy de KM0."""

from contextlib import contextmanager
import threading
import time
from weakref import WeakKeyDictionary, finalize

from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session


class DatabaseMaintenanceError(RuntimeError):
    """La base está en mantenimiento o no quedó libre a tiempo."""


class DatabaseCoordinator:
    def __init__(self, engine: Engine):
        self.engine = engine
        self._condition = threading.Condition()
        self._maintenance = False
        self._connections = 0
        self._sessions = 0
        self._maintenance_owner = None
        self._internal_checkout_depth = 0
        event.listen(engine, "checkout", self._on_checkout)
        event.listen(engine, "checkin", self._on_checkin)

    def _on_checkout(self, _dbapi_connection, _connection_record, _connection_proxy) -> None:
        with self._condition:
            internal = (self._maintenance and self._maintenance_owner == threading.get_ident()
                        and self._internal_checkout_depth > 0)
            if self._maintenance and not internal:
                raise DatabaseMaintenanceError("KM0 está preparando una restauración. Intenta de nuevo en unos segundos.")
            self._connections += 1

    def _on_checkin(self, _dbapi_connection, _connection_record) -> None:
        with self._condition:
            if self._connections:
                self._connections -= 1
            self._condition.notify_all()

    @property
    def active_connections(self) -> int:
        with self._condition:
            return self._connections

    @property
    def active_sessions(self) -> int:
        with self._condition:
            return self._sessions

    def _pool_checked_out(self) -> int:
        checkedout = getattr(self.engine.pool, "checkedout", None)
        if checkedout is None:
            return 0
        try:
            return max(0, int(checkedout()))
        except (TypeError, ValueError):
            return 0

    def session_opening(self) -> None:
        with self._condition:
            if self._maintenance:
                raise DatabaseMaintenanceError("KM0 está preparando una restauración. Intenta de nuevo en unos segundos.")
            self._sessions += 1

    def session_closing(self) -> None:
        with self._condition:
            if self._sessions:
                self._sessions -= 1
            self._condition.notify_all()

    @contextmanager
    def maintenance(self, timeout: float = 5.0):
        deadline = time.monotonic() + max(0.0, timeout)
        with self._condition:
            if self._maintenance:
                raise DatabaseMaintenanceError("Ya hay una operación de mantenimiento en curso.")
            self._maintenance = True
            self._maintenance_owner = threading.get_ident()
            while self._sessions or self._connections or self._pool_checked_out():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    self._maintenance = False
                    self._maintenance_owner = None
                    self._condition.notify_all()
                    raise DatabaseMaintenanceError(
                        "Hay una operación usando la base de datos. Ciérrala e intenta restaurar de nuevo."
                    )
                self._condition.wait(remaining)
        try:
            yield
        finally:
            with self._condition:
                self._internal_checkout_depth = 0
                self._maintenance = False
                self._maintenance_owner = None
                self._condition.notify_all()

    @contextmanager
    def allow_internal_checkout(self):
        """Permite una verificación SQLAlchemy acotada desde el hilo restaurador."""
        with self._condition:
            if not self._maintenance or self._maintenance_owner != threading.get_ident():
                raise DatabaseMaintenanceError("La verificación interna requiere el bloqueo de mantenimiento.")
            self._internal_checkout_depth += 1
        try:
            yield
        finally:
            with self._condition:
                self._internal_checkout_depth -= 1
                self._condition.notify_all()


_registry_lock = threading.Lock()
_coordinators: WeakKeyDictionary[Engine, DatabaseCoordinator] = WeakKeyDictionary()


def coordinator_for(engine: Engine) -> DatabaseCoordinator:
    """Devuelve la barrera única asociada a un Engine."""
    with _registry_lock:
        coordinator = _coordinators.get(engine)
        if coordinator is None:
            coordinator = DatabaseCoordinator(engine)
            _coordinators[engine] = coordinator
        return coordinator


class CoordinatedSession(Session):
    """Session rastreada; una instancia cerrada se registra si se vuelve a usar."""

    def __init__(self, *args, coordinator: DatabaseCoordinator, **kwargs):
        self._coordinator = coordinator
        self._coordinator_registered = False
        self._session_finalizer = None
        self._register()
        try:
            super().__init__(*args, **kwargs)
        except Exception:
            self._unregister()
            raise

    def _register(self) -> None:
        if not self._coordinator_registered:
            self._coordinator.session_opening()
            self._coordinator_registered = True
            # The callback retains only the coordinator, never this Session.
            # If callers abandon a Session, its registration ends with collection.
            self._session_finalizer = finalize(self, self._coordinator.session_closing)

    def _unregister(self) -> None:
        if self._coordinator_registered:
            self._coordinator_registered = False
            finalizer = self._session_finalizer
            self._session_finalizer = None
            if finalizer is not None and finalizer.alive:
                finalizer()
            else:
                self._coordinator.session_closing()

    def _autobegin_t(self, begin: bool = False):
        self._register()
        return super()._autobegin_t(begin)

    def begin(self, nested: bool = False):
        self._register()
        return super().begin(nested=nested)

    def add(self, instance, _warn: bool = True):
        self._register()
        return super().add(instance, _warn=_warn)

    def add_all(self, instances):
        self._register()
        return super().add_all(instances)

    def delete(self, instance):
        self._register()
        return super().delete(instance)

    def flush(self, objects=None):
        self._register()
        return super().flush(objects=objects)

    def commit(self):
        self._register()
        return super().commit()

    def execute(self, statement, params=None, *, execution_options=None, bind_arguments=None, _parent_execute_state=None, _add_event=None):
        self._register()
        return super().execute(statement, params, execution_options=execution_options,
                               bind_arguments=bind_arguments, _parent_execute_state=_parent_execute_state,
                               _add_event=_add_event)

    def close(self) -> None:
        try:
            super().close()
        finally:
            self._unregister()
