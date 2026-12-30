"""Configuración de logging en la carpeta de usuario."""

import logging
from pathlib import Path


def configure_logging(log_directory: Path, level: str = "INFO") -> None:
    log_directory.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=getattr(logging, level, logging.INFO),
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        # A windowed Windows executable has no console and may
                        # expose sys.stderr as None. The file is the durable log.
                        handlers=[logging.FileHandler(log_directory / "taller.log", encoding="utf-8")],
                        force=True)
