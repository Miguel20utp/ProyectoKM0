"""Almacenamiento local de la actividad diaria del taller."""

from __future__ import annotations

import ctypes
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Iterator


NOMBRE_CARPETA = "InformesActividad"
NOMBRE_BASE_DATOS = "actividad.sqlite3"
NOMBRE_CARPETA_COPIAS = "copias_seguridad"
MAXIMO_COPIAS = 30


def _carpeta_documentos() -> Path:
    """Devuelve la carpeta Documentos conocida por Windows."""
    if hasattr(ctypes, "windll"):
        # GUID de FOLDERID_Documents para respetar carpetas redirigidas por Windows.
        class GUID(ctypes.Structure):
            _fields_ = [
                ("Data1", ctypes.c_ulong),
                ("Data2", ctypes.c_ushort),
                ("Data3", ctypes.c_ushort),
                ("Data4", ctypes.c_ubyte * 8),
            ]

        folder_id = GUID(
            0xFDD39AD0,
            0x238F,
            0x46AF,
            (ctypes.c_ubyte * 8)(0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7),
        )
        ruta = ctypes.c_wchar_p()
        resultado = ctypes.windll.shell32.SHGetKnownFolderPath(
            ctypes.byref(folder_id), 0, None, ctypes.byref(ruta)
        )
        if resultado == 0:
            try:
                return Path(ruta.value)
            finally:
                ctypes.windll.ole32.CoTaskMemFree(ruta)

    # Alternativa para desarrollo fuera de Windows.
    return Path.home() / "Documents"


class AlmacenamientoActividad:
    """Gestiona SQLite, las copias de seguridad y el estado de cada jornada."""

    def __init__(self, carpeta_documentos: Path | None = None):
        documentos = carpeta_documentos or _carpeta_documentos()
        self.carpeta = documentos / NOMBRE_CARPETA
        self.ruta_db = self.carpeta / NOMBRE_BASE_DATOS
        self.carpeta_copias = self.carpeta / NOMBRE_CARPETA_COPIAS

    def iniciar(self) -> Path:
        """Crea el almacenamiento, prepara el esquema y guarda una copia al iniciar."""
        self.carpeta.mkdir(parents=True, exist_ok=True)
        self.carpeta_copias.mkdir(parents=True, exist_ok=True)
        with self._conectar() as conexion:
            self._crear_esquema(conexion)
        self._crear_copia()
        self._depurar_copias()
        return self.ruta_db

    @contextmanager
    def _conectar(self) -> Iterator[sqlite3.Connection]:
        """Abre una conexión y garantiza su cierre al terminar."""
        conexion = sqlite3.connect(self.ruta_db, timeout=30)
        conexion.row_factory = sqlite3.Row
        conexion.execute("PRAGMA foreign_keys = ON")
        try:
            yield conexion
            conexion.commit()
        except Exception:
            conexion.rollback()
            raise
        finally:
            conexion.close()

    @staticmethod
    def _crear_esquema(conexion: sqlite3.Connection) -> None:
        """Crea las tablas iniciales sin alterar datos existentes."""
        conexion.executescript(
            """
            CREATE TABLE IF NOT EXISTS registros (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha TEXT NOT NULL,
                actividad TEXT NOT NULL,
                bicicleta TEXT NOT NULL DEFAULT '',
                marca TEXT NOT NULL DEFAULT '',
                cliente TEXT NOT NULL DEFAULT '',
                valor_trabajo INTEGER NOT NULL DEFAULT 0 CHECK (valor_trabajo >= 0),
                repuestos TEXT NOT NULL DEFAULT '',
                valor_repuestos INTEGER NOT NULL DEFAULT 0 CHECK (valor_repuestos >= 0),
                comision INTEGER NOT NULL DEFAULT 0 CHECK (comision >= 0),
                total INTEGER NOT NULL DEFAULT 0 CHECK (total >= 0),
                pago TEXT NOT NULL CHECK (pago IN ('SI', 'PENDIENTE')),
                tecnico TEXT NOT NULL DEFAULT '',
                creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                actualizado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE INDEX IF NOT EXISTS idx_registros_fecha ON registros(fecha);

            CREATE TABLE IF NOT EXISTS jornadas (
                fecha TEXT PRIMARY KEY,
                estado TEXT NOT NULL DEFAULT 'abierto'
                    CHECK (estado IN ('abierto', 'cerrado')),
                cerrado_en TEXT,
                reabierto_en TEXT
            );
            """
        )

    def _crear_copia(self) -> Path:
        """Crea una copia coherente usando la API de respaldo de SQLite."""
        marca_tiempo = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        destino = self.carpeta_copias / f"actividad_{marca_tiempo}.sqlite3"
        with self._conectar() as origen:
            with sqlite3.connect(destino) as copia:
                origen.backup(copia)
        return destino

    def _depurar_copias(self) -> None:
        """Conserva las 30 copias más recientes y elimina las anteriores."""
        copias = sorted(
            self.carpeta_copias.glob("actividad_*.sqlite3"),
            key=lambda ruta: ruta.stat().st_mtime_ns,
            reverse=True,
        )
        for copia_antigua in copias[MAXIMO_COPIAS:]:
            copia_antigua.unlink()

    def estado_jornada(self, fecha: date | str | None = None) -> str:
        """Devuelve 'abierto' si la fecha aún no tiene estado guardado."""
        fecha_txt = _fecha_iso(fecha)
        with self._conectar() as conexion:
            fila = conexion.execute(
                "SELECT estado FROM jornadas WHERE fecha = ?", (fecha_txt,)
            ).fetchone()
        return fila["estado"] if fila else "abierto"

    def cerrar_dia(self, fecha: date | str | None = None) -> None:
        """Marca la jornada como cerrada de forma persistente."""
        fecha_txt = _fecha_iso(fecha)
        ahora = datetime.now().isoformat(timespec="seconds")
        with self._conectar() as conexion:
            conexion.execute(
                """INSERT INTO jornadas (fecha, estado, cerrado_en, reabierto_en)
                   VALUES (?, 'cerrado', ?, NULL)
                   ON CONFLICT(fecha) DO UPDATE SET
                       estado = 'cerrado', cerrado_en = excluded.cerrado_en""",
                (fecha_txt, ahora),
            )

    def reabrir_dia(self, fecha: date | str | None = None, *, confirmado: bool = False) -> None:
        """Reabre una jornada solo si quien llama confirma explícitamente."""
        if not confirmado:
            raise ValueError("Reabrir el día requiere confirmación explícita.")
        fecha_txt = _fecha_iso(fecha)
        ahora = datetime.now().isoformat(timespec="seconds")
        with self._conectar() as conexion:
            conexion.execute(
                """INSERT INTO jornadas (fecha, estado, cerrado_en, reabierto_en)
                   VALUES (?, 'abierto', NULL, ?)
                   ON CONFLICT(fecha) DO UPDATE SET
                       estado = 'abierto', reabierto_en = excluded.reabierto_en""",
                (fecha_txt, ahora),
            )


def _fecha_iso(fecha: date | str | None) -> str:
    """Valida y normaliza una fecha como AAAA-MM-DD."""
    if fecha is None:
        return date.today().isoformat()
    if isinstance(fecha, datetime):
        return fecha.date().isoformat()
    if isinstance(fecha, date):
        return fecha.isoformat()
    return date.fromisoformat(fecha).isoformat()


if __name__ == "__main__":
    almacen = AlmacenamientoActividad()
    ruta = almacen.iniciar()
    print(f"Almacenamiento listo: {ruta}")
