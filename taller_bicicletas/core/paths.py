"""Rutas de usuario independientes de la ubicación de instalación."""

from dataclasses import dataclass
import os
from pathlib import Path


def documents_directory() -> Path:
    """Encuentra Documentos en Windows y usa ~/Documents en otros sistemas."""
    override = os.getenv("TALLER_DOCUMENTS_DIR")
    if override:
        return Path(override).expanduser()
    if os.name == "nt":
        try:
            import ctypes

            class GUID(ctypes.Structure):
                _fields_ = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16),
                            ("Data3", ctypes.c_uint16), ("Data4", ctypes.c_ubyte * 8)]

            folder_id = GUID(0xFDD39AD0, 0x238F, 0x46AF,
                             (ctypes.c_ubyte * 8)(0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7))
            result = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(folder_id), 0, None,
                                                           ctypes.byref(result)) == 0:
                try:
                    return Path(result.value)
                finally:
                    ctypes.windll.ole32.CoTaskMemFree(result)
        except (AttributeError, OSError):
            pass
    return Path.home() / "Documents"


@dataclass(frozen=True)
class AppPaths:
    root: Path
    database: Path
    exportaciones: Path
    importaciones: Path
    respaldos: Path
    reportes: Path
    logs: Path

    @classmethod
    def create(cls, documents: Path | None = None) -> "AppPaths":
        root = (documents or documents_directory()) / "TallerBicicletas"
        paths = cls(root, root / "taller_bicicletas.sqlite3", root / "Exportaciones",
                    root / "Importaciones", root / "Respaldos", root / "Reportes", root / "Logs")
        for directory in (root, paths.exportaciones, paths.importaciones, paths.respaldos,
                          paths.reportes, paths.logs):
            directory.mkdir(parents=True, exist_ok=True)
        return paths
