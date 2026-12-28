import os
from pathlib import Path
import subprocess
import sys

import pytest

from taller_bicicletas.core.paths import AppPaths
from taller_bicicletas.core.single_instance import InstanceLockError, SingleInstanceGuard, lock_path_for_database


def test_lock_open_permission_error_is_not_reported_as_another_instance(tmp_path, monkeypatch):
    guard = SingleInstanceGuard(tmp_path / "locked" / "km0.lock")

    def deny_open(_path, *_args, **_kwargs):
        raise PermissionError("access denied")

    monkeypatch.setattr(Path, "open", deny_open)
    with pytest.raises(InstanceLockError, match="permisos"):
        guard.acquire()


def test_lock_is_released_after_abrupt_process_exit(tmp_path):
    path = tmp_path / "km0.lock"
    script = (
        "import os,sys; from pathlib import Path; "
        "from taller_bicicletas.core.single_instance import SingleInstanceGuard; "
        "g=SingleInstanceGuard(Path(sys.argv[1])); assert g.acquire(); os._exit(0)"
    )
    result = subprocess.run([sys.executable, "-c", script, str(path)], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0
    guard = SingleInstanceGuard(path)
    assert guard.acquire()
    guard.release()


@pytest.mark.parametrize("entrypoint", ["direct", "project"])
def test_both_application_entrypoints_reject_second_process_before_database_access(tmp_path, entrypoint):
    paths = AppPaths.create(tmp_path / "Documents")
    lock_path = lock_path_for_database(None, paths.database, paths.root)
    guard = SingleInstanceGuard(lock_path)
    assert guard.acquire()
    try:
        if entrypoint == "direct":
            script = (
                "from PySide6.QtWidgets import QMessageBox; QMessageBox.warning=lambda *a, **k: None; "
                "QMessageBox.critical=lambda *a, **k: None; "
                "from taller_bicicletas.main import main; raise SystemExit(main())"
            )
        else:
            script = (
                "from PySide6.QtWidgets import QMessageBox; QMessageBox.warning=lambda *a, **k: None; "
                "QMessageBox.critical=lambda *a, **k: None; "
                "import ProyectoKM0; raise SystemExit(ProyectoKM0.run())"
            )
        environment = os.environ.copy()
        environment["TALLER_DOCUMENTS_DIR"] = str(tmp_path / "Documents")
        environment["QT_QPA_PLATFORM"] = "offscreen"
        environment.pop("TALLER_DATABASE_URL", None)
        result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True,
                                timeout=15, env=environment)
        assert result.returncode == 1, result.stderr
        assert not paths.database.exists()
    finally:
        guard.release()
