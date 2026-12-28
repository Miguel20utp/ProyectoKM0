"""Arranque de la aplicación de escritorio."""

import logging
import sys
from PySide6.QtWidgets import QApplication, QMessageBox

from taller_bicicletas.core.config import Settings
from taller_bicicletas.core.logging_config import configure_logging
from taller_bicicletas.core.paths import AppPaths
from taller_bicicletas.core.single_instance import InstanceLockError, SingleInstanceGuard, lock_path_for_database
from taller_bicicletas.services.database_service import initialize_storage
from taller_bicicletas.database.session import make_session_factory
from taller_bicicletas.views.main_window import MainWindow

logger = logging.getLogger(__name__)


def _handle_uncaught_exception(exc_type, exc_value, exc_traceback) -> None:
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_traceback)
        return
    logger.critical("Excepción no controlada", exc_info=(exc_type, exc_value, exc_traceback))


def _run_application(settings: Settings, paths: AppPaths) -> int:
    configure_logging(paths.logs, settings.log_level)
    sys.excepthook = _handle_uncaught_exception
    try:
        engine = initialize_storage(paths.database, settings.database_url)
        logger.info("Base de datos lista")
    except Exception:
        logger.exception("No fue posible inicializar la base de datos")
        app = QApplication.instance() or QApplication(sys.argv)
        QMessageBox.critical(None, "Error de inicio", "No fue posible preparar la base de datos. Revisa el archivo de registro en Documentos/TallerBicicletas/Logs.")
        return 1
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(settings.app_name)
    app.setStyle("Fusion")
    window = MainWindow(make_session_factory(engine), engine=engine, backup_dir=paths.respaldos)
    window.show()
    result = app.exec()
    engine.dispose()
    return result


def main() -> int:
    settings = Settings.from_environment()
    paths = AppPaths.create()
    guard = SingleInstanceGuard(lock_path_for_database(settings.database_url, paths.database, paths.root))
    try:
        acquired = guard.acquire()
    except InstanceLockError as exc:
        QApplication.instance() or QApplication(sys.argv)
        QMessageBox.critical(None, "No se pudo iniciar KM0", str(exc))
        return 1
    if not acquired:
        QApplication.instance() or QApplication(sys.argv)
        QMessageBox.warning(None, "KM0 ya está abierto", "Cierra la ventana de KM0 que ya está abierta antes de iniciar otra.")
        return 1
    try:
        return _run_application(settings, paths)
    finally:
        guard.release()


if __name__ == "__main__":
    raise SystemExit(main())
